"""Validate mechanical fit, inspection coverage and same-depot stock assembly."""
from service.domain import pedal_fit
from service.domain.availability import Window
from tests.test_domain_workflow import Workbench


class PedalFitTests(Workbench):
    def setUp(self):
        super().setUp()
        raw = self.feed["records"]
        self.parts = [pedal_fit.normalize(row) for row in raw[:4]]
        self.query = pedal_fit.query({key: self.request[key] for key in (*pedal_fit.REQUIRED, "prefer_depot")})
        self.span = Window(self.request["start_at"], self.request["end_at"])

    def test_adapter_bridges_the_cataloged_pair(self):
        first = pedal_fit.rank(self.parts[:3], self.query, self.span, self.at)[0]
        self.assertEqual(first["resources"], ["platform-12", "clip-pair", "bridge-9"])
        self.assertEqual(first["evidence"]["clearance_mm"], 9)
        self.assertTrue(first["evidence"]["adapter_required"])

    def test_correct_native_crank_bypasses_adapter(self):
        options = pedal_fit.rank(self.parts[:2], self.query | {"crank": "deck-m"}, self.span, self.at)
        self.assertEqual(len(options), 1)
        self.assertFalse(options[0]["evidence"]["adapter_required"])

    def test_cross_depot_strap_does_not_make_a_kit(self):
        self.assertEqual(pedal_fit.rank([self.parts[0], *self.parts[2:]], self.query, self.span, self.at), [])

    def test_narrow_adapter_or_very_loose_strap_discards_the_combination(self):
        pedal, strap, adapter, unused = self.parts
        self.assertFalse(pedal_fit.rank([pedal, strap, adapter | {"width_mm": 89}], self.query, self.span, self.at))
        one = pedal | {"width_mm": 128}
        two = strap | {"width_mm": 127}
        self.assertFalse(pedal_fit.rank([one, two, adapter | {"width_mm": 140}], self.query, self.span, self.at))

    def test_boolean_and_unpaired_stock_fail_source_validation(self):
        row = self.feed["records"][0]
        for changes in ({"count": True}, {"side": "right"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                pedal_fit.normalize(row | changes)

    def test_examination_horizon_and_force_evidence(self):
        pedal = self.parts[0]
        self.assertEqual(pedal_fit.exclude(pedal | {"examined_at": self.at + 1}, self.query, self.span, self.at),
                         "stale_inspection")
        self.assertEqual(pedal_fit.exclude(pedal | {"usable_until": self.span.end - 1}, self.query, self.span, self.at),
                         "inspection_ends_before_return")
        self.assertEqual(pedal_fit.exclude(pedal | {"force_class": 1}, self.query, self.span, self.at), "force_class")

    def test_scarce_strap_does_not_create_duplicate_backups(self):
        pedal, strap, adapter, unused = self.parts
        second = pedal | {"id": "platform-spare", "quality": 1}
        outcomes = pedal_fit.rank([second, adapter, strap, pedal], self.query, self.span, self.at)
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(outcomes[0]["resources"][0], pedal["id"])

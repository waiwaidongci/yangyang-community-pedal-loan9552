"""Bind catalog publication, live recommendations and downstream decisions."""
from . import availability, catalog, commitments, shortlist
from . import pedal_fit as rules


def configure(db):
    catalog.configure(db)
    availability.configure(db)
    shortlist.configure(db)
    commitments.configure(db)


def stage(db, data):
    return catalog.stage(db, data, rules.normalize)


def recommend(db, data):
    return shortlist.assemble(db, data, rules, commitments.occupied)


def issue(db, data):
    return commitments.issue(db, data, rules)


ACTIONS = {
    "stage-pedal-supply": stage,
    "open-pedal-supply": catalog.activate,
    "catalog-history": catalog.overview,
    "post-stock-quarantine": availability.post,
    "notice-history": availability.history,
    "inspect-availability": availability.impact,
    "recommend-pedal-kit": recommend,
    "inspect-offer": shortlist.inspect,
    "list-recent-offers": shortlist.recent,
    "reserve-pedal-kit": issue,
    "inspect-pedal-reservation": commitments.inspect,
    "release-pedal-reservation": commitments.withdraw,
    "list-occupied-resources": commitments.schedule,
    **rules.ACTIONS,
}
# Mutable recommendations and live decisions always recheck upstream state.
REPLAY_ACTIONS = set()

class RoutingError(Exception):
    """A provider or route-planning error safe to translate into an API response."""


class InvalidLocation(RoutingError):
    pass


class NoFeasibleFuelPlan(RoutingError):
    pass


class UnexpectedPageError(Exception):
    """
    The site answered, but not with an outages page (e.g. a maintenance or "blocked" page).

    Every `EneaOutagesClient` method that fetches data can raise it. It means that nothing is
    known about current outages, which is different from an empty list ("no outages").
    """

"""Fehlerarten des CDP-Clients."""


class CdpError(Exception):
    """Oberklasse aller CDP-Fehler."""


class CdpConnectionError(CdpError):
    """Verbindung kam nicht zustande oder brach ab."""


class CdpTimeoutError(CdpError):
    """Auf die Antwort zu einer Anfrage wurde vergeblich gewartet."""


class CdpProtocolError(CdpError):
    """Der Browser hat die Anfrage mit einem `error`-Objekt beantwortet."""


class CdpEvaluationError(CdpError):
    """Das injizierte JavaScript hat in der Seite eine Ausnahme geworfen."""

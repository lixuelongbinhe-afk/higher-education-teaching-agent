__all__ = ["ApplicationContainer"]


def __getattr__(name: str):
    if name == "ApplicationContainer":
        from backend.services.container import ApplicationContainer

        return ApplicationContainer
    raise AttributeError(name)

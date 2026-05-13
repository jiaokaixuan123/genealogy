from .services import accessible_genealogies


def current_genealogy(request):
    if not request.user.is_authenticated:
        return {}

    genealogies = accessible_genealogies(request.user)
    current = None
    current_id = request.session.get("current_genealogy_id")

    if current_id:
        current = genealogies.filter(id=current_id).first()

    if current is None and genealogies.exists():
        current = genealogies.first()

    return {
        "nav_genealogies": genealogies,
        "nav_current_genealogy": current,
    }

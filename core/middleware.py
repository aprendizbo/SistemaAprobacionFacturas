class NoCacheAuthenticatedMiddleware:
    """
    Evita que el navegador almacene en caché vistas privadas de usuarios
    autenticados, impidiendo visualizar datos al presionar 'Atrás' tras
    cerrar sesión.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        if request.user.is_authenticated and not request.path.startswith("/static/"):
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"

        return response
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

# Aquí irán las vistas para reportar novedades, reactivar facturas y eliminación lógica
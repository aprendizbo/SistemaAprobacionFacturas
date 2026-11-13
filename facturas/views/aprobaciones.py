from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

# Aquí irán las vistas de la bandeja de entrada, aprobar y rechazar facturas
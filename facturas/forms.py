
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from facturas.models import Factura


Usuario = get_user_model()


class FacturaForm(forms.ModelForm):
    class Meta:
        model = Factura
        fields = (
            "numero_factura",
            "proveedor",
            "fecha_emision",
            "fecha_vencimiento",
            "valor",
        )
        widgets = {
            "fecha_emision": forms.DateInput(attrs={"type": "date"}),
            "fecha_vencimiento": forms.DateInput(attrs={"type": "date"}),
            "valor": forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
        }

    def clean_numero_factura(self):
        numero = self.cleaned_data["numero_factura"].strip()

        if Factura.objects.filter(
            numero_factura__iexact=numero,
            eliminada_logicamente=False,
        ).exists():
            raise ValidationError(
                "Ya existe una factura activa con este número."
            )

        return numero

    def clean(self):
        cleaned_data = super().clean()

        fecha_emision = cleaned_data.get("fecha_emision")
        fecha_vencimiento = cleaned_data.get("fecha_vencimiento")

        if (
            fecha_emision
            and fecha_vencimiento
            and fecha_vencimiento < fecha_emision
        ):
            self.add_error(
                "fecha_vencimiento",
                "La fecha de vencimiento no puede ser anterior a la fecha de emisión.",
            )

        if not Usuario.objects.filter(
            perfil="APROBADOR",
            is_active=True,
        ).exists():
            raise ValidationError(
                "No es posible cargar la factura porque no hay usuarios activos con perfil APROBADOR."
            )

        return cleaned_data


def validar_documentos(archivos):
    extensiones_permitidas = {".pdf", ".xls", ".xlsx", ".doc", ".docx"}
    maximo_por_archivo = 10 * 1024 * 1024

    if not archivos:
        raise ValidationError("Debes adjuntar al menos un documento.")

    for archivo in archivos:
        nombre = archivo.name.lower()
        extension = "." + nombre.rsplit(".", 1)[-1] if "." in nombre else ""

        if extension not in extensiones_permitidas:
            raise ValidationError(
                f"El archivo {archivo.name} tiene un formato no permitido."
            )

        if archivo.size > maximo_por_archivo:
            raise ValidationError(
                f"El archivo {archivo.name} supera el máximo de 10 MB."
            )

    return archivos

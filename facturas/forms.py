from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from core.models import Area
from facturas.models import Factura


Usuario = get_user_model()

FIRMAS_BINARIAS_PERMITIDAS = {
    ".pdf": (b"%PDF-",),
    ".xlsx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    ".docx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    ".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"PK\x03\x04"),
    ".doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"PK\x03\x04"),
}


class FacturaForm(forms.ModelForm):
    area = forms.ModelChoiceField(
        queryset=Area.objects.filter(activa=True).order_by("nombre"),
        required=True,
        empty_label="Seleccione un área...",
        label="Área destino",
    )

    class Meta:
        model = Factura
        fields = (
            "numero_factura",
            "proveedor",
            "area",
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
        return self.cleaned_data["numero_factura"].strip()

    def clean_proveedor(self):
        return self.cleaned_data["proveedor"].strip()

    def clean(self):
        cleaned_data = super().clean()

        numero = cleaned_data.get("numero_factura")
        proveedor = cleaned_data.get("proveedor")
        fecha_emision = cleaned_data.get("fecha_emision")
        fecha_vencimiento = cleaned_data.get("fecha_vencimiento")

        if numero and proveedor:
            qs_duplicada = Factura.objects.filter(
                numero_factura__iexact=numero,
                proveedor__iexact=proveedor,
                eliminada_logicamente=False,
            )
            if self.instance and self.instance.pk:
                qs_duplicada = qs_duplicada.exclude(pk=self.instance.pk)

            if qs_duplicada.exists():
                self.add_error(
                    "numero_factura",
                    "Ya existe una factura activa con este número para el mismo proveedor.",
                )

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


class ReenvioFacturaForm(FacturaForm):
    pass


def validar_documentos(archivos):
    extensiones_permitidas = set(FIRMAS_BINARIAS_PERMITIDAS.keys())
    maximo_por_archivo = 10 * 1024 * 1024

    if not archivos:
        raise ValidationError("Debes adjuntar al menos un documento.")

    for archivo in archivos:
        nombre_original = (archivo.name or "").strip()

        if not nombre_original or "/" in nombre_original or "\\" in nombre_original or ".." in nombre_original:
            raise ValidationError(
                "El nombre del archivo contiene caracteres no permitidos."
            )

        nombre = nombre_original.lower()
        extension = "." + nombre.rsplit(".", 1)[-1] if "." in nombre else ""

        if extension not in extensiones_permitidas:
            raise ValidationError(
                f"El archivo {nombre_original} tiene un formato no permitido."
            )

        if archivo.size <= 0:
            raise ValidationError(
                f"El archivo {nombre_original} está vacío."
            )

        if archivo.size > maximo_por_archivo:
            raise ValidationError(
                f"El archivo {nombre_original} supera el máximo de 10 MB."
            )

        try:
            cabecera = archivo.read(8)
        finally:
            archivo.seek(0)

        firmas_validas = FIRMAS_BINARIAS_PERMITIDAS[extension]
        if not any(cabecera.startswith(firma) for firma in firmas_validas):
            raise ValidationError(
                f"El contenido del archivo {nombre_original} no corresponde a un documento {extension.upper()} válido."
            )

    return archivos
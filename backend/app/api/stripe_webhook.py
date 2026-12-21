"""Avisos de Stripe: `POST /api/stripe/webhook` (feature 015, research R6).

Sin sesión, Origin ni CSRF: la autenticidad la da la firma `Stripe-Signature` sobre el cuerpo en
bruto (FR-014). Las demás rutas los conservan. Con el área apagada, 404 (FR-057); con
`PAGOS_ACTIVOS=no` sigue procesando, para no perder un cobro ya iniciado (FR-048).
"""

from fastapi import APIRouter, Depends

from app.api.deps_area import area_activa

router = APIRouter(prefix="/api/stripe", tags=["stripe"], dependencies=[Depends(area_activa)])

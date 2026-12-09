"""Schemas de los tokens de agente."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApiTokenCreate(BaseModel):
    """
    Alta de un token. **No hay campo de secreto**: lo genera el servidor.

    ``name`` es obligatorio y describe la máquina o el repo destino. No es burocracia: la
    revocación granular depende de que sea uno por uno, y un token compartido entre seis
    máquinas es un token que **nadie revoca**.
    """

    name: str = Field(..., min_length=3, max_length=128, description="Máquina o repo destino")
    project_id: int = Field(
        ...,
        ge=1,
        description=(
            "Obligatorio: un token sin proyecto no alcanzaría ninguna base, así que lo único "
            "que podría significar es 'token global'"
        ),
    )
    scopes: list[str] = Field(
        default_factory=list,
        description="Vacío = solo 'blueprints.read'. Se valida contra el techo de agente",
    )
    expires_in_days: int | None = Field(
        None, ge=1, description="Default y tope: MCP_TOKEN_MAX_TTL_DAYS (90). Sin perpetuos"
    )
    note: str | None = None
    can_read_unassigned_databases: bool = Field(
        False,
        description=(
            "Permiso 'ver bases de datos sin proyecto asignado'. Una base sin blueprint no tiene "
            "proyecto (el proyecto se hereda del blueprint); con esto en true el token también "
            "alcanza esas bases, siempre sujetas a entorno con agentes, opt-in por base y sin "
            "veto. Las bases CON blueprint siguen la regla de siempre. Default false. Prenderlo exige environments.write o access.admin"
        ),
    )


class ApiTokenUpdate(BaseModel):
    """
    Edición de un token existente: ``scopes`` (reemplazo completo de la lista) y/o
    ``can_read_unassigned_databases``. Hay que mandar al menos uno; lo que no se manda no cambia.

    Nombre, TTL, proyecto y secreto no se tocan: los scopes viven en la fila y no dentro del
    bearer, así que ampliarlos no obliga a reemitir ni a redistribuir el secreto. Lista vacía
    es 422 (``min_length=1``): un token sin permisos no sirve para nada, y lo que corresponde
    es revocarlo. ``extra="forbid"`` evita que un campo mal escrito (``name``, ``project_id``)
    se ignore en silencio y el operador crea que lo cambió.
    """

    model_config = ConfigDict(extra="forbid")

    scopes: list[str] | None = Field(
        None,
        min_length=1,
        description="Lista COMPLETA de scopes. Se valida contra el techo de agente",
    )
    can_read_unassigned_databases: bool | None = Field(
        None,
        description=(
            "Permiso 'ver bases de datos sin proyecto asignado'. Una base sin blueprint no tiene "
            "proyecto (el proyecto se hereda del blueprint); con esto en true el token también "
            "alcanza esas bases, siempre sujetas a entorno con agentes, opt-in por base y sin "
            "veto. Las bases CON blueprint siguen la regla de siempre. Omitirlo deja el valor actual. Prenderlo exige environments.write o access.admin; apagarlo no"
        ),
    )

    @model_validator(mode="after")
    def _require_at_least_one_field(self):
        if self.scopes is None and self.can_read_unassigned_databases is None:
            raise ValueError("Mandá al menos 'scopes' o 'can_read_unassigned_databases'.")
        return self


class ApiTokenOut(BaseModel):
    """
    Un token. **Nunca lleva el secreto ni su HMAC.**

    ``token_id`` sí, porque es la parte pública y es lo que aparece en el rastro de auditoría:
    sin él, una fila `mcp.*` no se puede cruzar con el token que la originó.
    """

    id: int
    token_id: str
    name: str
    scopes: list[str]
    project_id: int
    can_read_unassigned_databases: bool = False
    expires_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    note: str | None = None
    active: bool
    created_at: datetime | None = None


class ApiTokenCreatedOut(ApiTokenOut):
    """
    El alta, con el bearer completo.

    **Se muestra UNA vez y no se guarda**: lo que persiste es su HMAC. Si se pierde, se emite
    otro — un sistema que pueda mostrarlo de nuevo es un sistema que lo tiene.
    """

    token: str = Field(
        ...,
        description=(
            "El bearer completo, formato 'datum.<id>.<secreto>' (los tokens legados 'dbgw.<id>.<secreto>' siguen siendo válidos). Se muestra una sola vez. "
            "Distribuilo por variable de entorno en el .mcp.json del repo, nunca como literal"
        ),
    )

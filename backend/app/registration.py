from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints
from typing import Annotated


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")


DocumentReference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class ApplicantForm(Form):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    ci: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=3, max_length=30)]
    referencia_documental: DocumentReference


class CorrectionForm(Form):
    referencia_documental: DocumentReference


class DecisionForm(Form):
    respuesta: StrictBool


FORMS = {
    "solicitud_cliente": ApplicantForm,
    "subsanar_documentos": CorrectionForm,
    "decision": DecisionForm,
}


from typing import Annotated

from pydantic import BaseModel, ConfigDict, FiniteFloat, StringConstraints


Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class SignBeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    loom: Code
    right_rate: FiniteFloat | None = None
    left_rate: FiniteFloat | None = None
    pause: FiniteFloat | None = None
    signed: bool = True
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ''


class FindRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    loom: Code
    start_beat: Code
    target_pattern: Code


class ResumeRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code


class ReplanRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code


class RunCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code


class ReleaseRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    sign: SignBeat | None = None


class ConfirmStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    beat: Code

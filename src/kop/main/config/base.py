from typing import Annotated, ClassVar

from pydantic import BaseModel, ConfigDict, Field


type Port = Annotated[int, Field(ge=1, le=65535)]
type Name = Annotated[str, Field(min_length=1)]


class BaseConfig(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

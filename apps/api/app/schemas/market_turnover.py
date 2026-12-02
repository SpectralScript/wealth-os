from pydantic import BaseModel, ConfigDict, FiniteFloat


class ChartTurnoverAveragesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    volume: dict[int, FiniteFloat | None]
    amount: dict[int, FiniteFloat | None]

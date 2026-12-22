from datetime import date

from pydantic import BaseModel, Field


class DatasetSummary(BaseModel):
    database_rows: int = Field(ge=0)
    order_date_min: date
    order_date_max: date
    ship_date_min: date
    ship_date_max: date


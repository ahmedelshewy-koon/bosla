from pydantic import BaseModel, Field


class StoreGrant(BaseModel):
    store_id: int
    role: str


class OrganizationUserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=320)
    organization_role: str = "viewer"
    stores: list[StoreGrant] = []


class OrganizationUserUpdate(BaseModel):
    organization_role: str | None = None
    is_active: bool | None = None
    stores: list[StoreGrant] | None = None

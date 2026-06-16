"""Pydantic v2 models for Amilia API reservation responses.

Field names match the Amilia API exactly (PascalCase). Pydantic will raise a
clear ValidationError if a required field is missing or wrongly typed, surfacing
API shape changes immediately rather than as a downstream KeyError.

NOTE: Several sub-object ID fields (ClientReservation, FacilityBooking) are
marked with comments indicating they need verification against a real API
response. See open questions in the plan.
"""

from typing import Optional
from pydantic import BaseModel, Field

# Sub-model class names use a "Info" suffix to avoid colliding with the
# PascalCase field names on Reservation (e.g. field "Location" vs class "Location").


class AddressInfo(BaseModel):
    Address1: Optional[str] = None
    City: Optional[str] = None
    StateProvince: Optional[str] = None
    ZipPostalCode: Optional[str] = None
    Country: Optional[str] = None
    Latitude: Optional[float] = None
    Longitude: Optional[float] = None

    model_config = {"extra": "allow"}


class LocationInfo(BaseModel):
    Id: Optional[int] = None
    Name: Optional[str] = None
    Address: Optional[AddressInfo] = None


class BookingTypeInfo(BaseModel):
    Id: Optional[int] = None
    Name: Optional[str] = None
    Color: Optional[str] = None


class ContractInfo(BaseModel):
    Id: Optional[int] = None
    ContractNumber: Optional[str] = None


class ClientInfo(BaseModel):
    Id: Optional[int] = None
    FirstName: Optional[str] = None
    LastName: Optional[str] = None
    Email: Optional[str] = None

    @property
    def display_name(self) -> str:
        parts = [p for p in (self.FirstName, self.LastName) if p]
        return " ".join(parts) if parts else ""


class AdminBookingDetail(BaseModel):
    Id: Optional[int] = None


class ClientReservationDetail(BaseModel):
    # TODO: verify exact ID field name from a real API response.
    # Common candidates: Id, ReservationId, ClientReservationId.
    Id: Optional[int] = None


class ActivityDetail(BaseModel):
    Id: Optional[int] = None
    Name: Optional[str] = None


class DropInDetail(BaseModel):
    OccurrenceId: int
    OccurrenceDate: Optional[str] = None


class PersonInfo(BaseModel):
    """Participant details returned by the registrations endpoint."""
    Id: Optional[int] = None
    FirstName: Optional[str] = None
    LastName: Optional[str] = None
    FullName: Optional[str] = None
    Email: Optional[str] = None
    Telephone: Optional[str] = None
    TelephoneMobile: Optional[str] = None

    model_config = {"extra": "allow"}

    @property
    def display_name(self) -> str:
        if self.FullName:
            return self.FullName
        parts = [p for p in (self.FirstName, self.LastName) if p]
        return " ".join(parts) if parts else ""

    @property
    def best_phone(self) -> str | None:
        return self.TelephoneMobile or self.Telephone or None


class Reservation(BaseModel):
    """A single time-slot booking from the Amilia reservations endpoint."""

    ReservationId: Optional[str] = None
    Title: Optional[str] = None
    Type: str  # RentalContract | FacilityBooking | AdminBooking | ClientReservation | Activity
    Start: str  # ISO 8601 — verify offset vs UTC vs naive against real data
    End: str
    AllDay: bool = False
    IsCancelled: bool = False
    Location: Optional[LocationInfo] = None
    BookingType: Optional[BookingTypeInfo] = None
    Contract: Optional[ContractInfo] = None
    Client: Optional[ClientInfo] = None
    AdminBooking: Optional[AdminBookingDetail] = None
    ClientReservation: Optional[ClientReservationDetail] = None
    Activity: Optional[ActivityDetail] = None

    # Preserve any unknown fields for debugging/logging without crashing
    model_config = {"extra": "allow"}


class PagingInfo(BaseModel):
    TotalCount: int = 0
    Next: Optional[str] = None  # Full URL or null — verify format from real response


class ReservationsPage(BaseModel):
    Items: list[Reservation] = Field(default_factory=list)
    Paging: PagingInfo = Field(default_factory=PagingInfo)


class Registration(BaseModel):
    RegistrationId: Optional[str] = None
    Activity: Optional[ActivityDetail] = None
    DropIn: Optional[DropInDetail] = None
    IsCancelled: bool = False
    RegistrationType: Optional[str] = None
    Person: Optional[PersonInfo] = None

    model_config = {"extra": "allow"}


class RegistrationsPage(BaseModel):
    Items: list[Registration] = Field(default_factory=list)
    Paging: PagingInfo = Field(default_factory=PagingInfo)

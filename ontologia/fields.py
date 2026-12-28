"""Minimal Django adaptation for PostgreSQL pgvector columns."""

from django.db import models


def serialize_vector(values):
    """Serialize numeric values as PostgreSQL's text representation of vector."""

    return "[" + ",".join(format(float(value), ".17g") for value in values) + "]"


class VectorField(models.Field):
    """A fixed-dimension pgvector field requiring no Python client dependency."""

    def __init__(self, *args, dimensions, **kwargs):
        self.dimensions = dimensions
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs["dimensions"] = self.dimensions
        return name, path, args, kwargs

    def db_type(self, connection):
        return f"vector({self.dimensions})"

    def get_prep_value(self, value):
        if value is None or isinstance(value, str):
            return value
        values = list(value)
        if len(values) != self.dimensions:
            raise ValueError(f"expected {self.dimensions} vector dimensions")
        return serialize_vector(values)

    def get_placeholder(self, placeholder, connection, compiler):
        return f"{placeholder}::vector"

    def get_placeholder_sql(self, value, compiler, connection):
        """Cast inserted and updated text parameters to the vector column."""

        return "%s::vector", [value]

    def from_db_value(self, value, expression, connection):
        if value is None or not isinstance(value, str):
            return value
        return [float(item) for item in value.strip("[]").split(",")]

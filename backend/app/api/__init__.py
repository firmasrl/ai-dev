"""API layer (FastAPI routers and request/response schemas).

The outermost layer: it turns HTTP requests into calls on application
services and their results back into JSON. Every route that touches team data
will call the AccessPolicy check (NFR-04). No business rules live here.
"""

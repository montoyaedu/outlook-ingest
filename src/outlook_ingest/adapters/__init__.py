"""Adapters bridge domain ports to concrete infrastructure.

Each subpackage owns one external system. Adapters are the only place where
vendor SDK types are allowed to leak in.
"""

# Multi-stage Dockerfile for the Azure Functions Python worker.
# Use the official Microsoft base image to match the managed runtime exactly.

ARG PYTHON_VERSION=3.12
ARG FUNCTIONS_VERSION=4

FROM mcr.microsoft.com/azure-functions/python:${FUNCTIONS_VERSION}-python${PYTHON_VERSION} AS base

ENV AzureWebJobsScriptRoot=/home/site/wwwroot \
    AzureFunctionsJobHost__Logging__Console__IsEnabled=true \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /home/site/wwwroot

# Layer dependencies first for cache-friendly builds.
COPY functions/requirements.txt ./requirements.txt
COPY pyproject.toml ./pyproject.toml
COPY src ./src

RUN python -m pip install --upgrade pip \
 && python -m pip install --target="/home/site/wwwroot/.python_packages/lib/site-packages" -r requirements.txt \
 && python -m pip install --target="/home/site/wwwroot/.python_packages/lib/site-packages" .

COPY functions/ ./

# Drop priv: the base image already runs as a non-root user, but we make sure.
USER 1001

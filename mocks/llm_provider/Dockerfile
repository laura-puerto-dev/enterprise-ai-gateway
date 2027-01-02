# Build the application environment from locked dependencies.
FROM docker.io/library/python:3.12.16-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Verify that the build context contains only authorized files.
COPY . /build/context/

RUN python -c "from pathlib import Path; root = Path('/build/context'); actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}; expected = {'mocks/__init__.py', 'mocks/llm_provider/__init__.py', 'mocks/llm_provider/main.py', 'mocks/llm_provider/models.py', 'mocks/llm_provider/schemas.py', 'mocks/llm_provider/requirements.txt', 'mocks/llm_provider/Dockerfile', 'mocks/llm_provider/Dockerfile.dockerignore'}; assert actual == expected, 'Unexpected or missing build context files'"

# Download the reviewed installer and verify its integrity before execution.
ADD --checksum=sha256:71138adf1f4ca900cdb7d289c21b7494329f2332b6d85f0e1c42108c0384ed3e \
    https://files.pythonhosted.org/packages/f3/6e/1736e5b4ae2b778ef2f81c47d797de9f891d4d8acb047a24ca37a60294dd/pip-26.2.1-py3-none-any.whl \
    /opt/bootstrap/pip-26.2.1-py3-none-any.whl

# Verify that Python imports the reviewed installer from the wheel.
RUN PYTHONPATH=/opt/bootstrap/pip-26.2.1-py3-none-any.whl \
    python -c "import pip; assert pip.__version__ == '26.2.1'; assert pip.__file__.startswith('/opt/bootstrap/pip-26.2.1-py3-none-any.whl/')"

# Create an application environment without a package installer.
RUN python -m venv --without-pip /opt/venv

# Install only hash-verified wheels from the official package index.
RUN PYTHONPATH=/opt/bootstrap/pip-26.2.1-py3-none-any.whl \
    python -m pip --isolated --disable-pip-version-check \
    --python /opt/venv install \
    --index-url https://pypi.org/simple \
    --require-hashes \
    --only-binary=:all: \
    --no-cache-dir \
    --no-input \
    -r /build/context/mocks/llm_provider/requirements.txt

# Validate the installed dependency graph.
RUN PYTHONPATH=/opt/bootstrap/pip-26.2.1-py3-none-any.whl \
    python -m pip --isolated --disable-pip-version-check \
    --python /opt/venv check

# Ensure that the application environment does not contain pip.
RUN /opt/venv/bin/python -c "import importlib.util; assert importlib.util.find_spec('pip') is None"


# Create the minimal application runtime.
FROM docker.io/library/python:3.12.16-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

WORKDIR /app

# Remove the inherited installer and its bundled bootstrap module.
RUN rm -rf \
    /usr/local/lib/python3.12/site-packages/pip \
    /usr/local/lib/python3.12/site-packages/pip-*.dist-info \
    /usr/local/lib/python3.12/ensurepip \
    /usr/local/bin/pip \
    /usr/local/bin/pip3 \
    /usr/local/bin/pip3.12

# Create a dedicated non-root runtime identity.
RUN addgroup -S -g 10001 mockprovider \
    && adduser -S -D -H -u 10001 -G mockprovider mockprovider

# Copy the validated application environment.
COPY --from=builder --chown=0:0 /opt/venv /opt/venv

# Create traversable, root-owned application directories.
RUN mkdir -p /app/mocks/llm_provider \
    && chmod 0755 /app /app/mocks /app/mocks/llm_provider

# Copy only the application source files.
COPY --chown=0:0 --chmod=0444 mocks/__init__.py /app/mocks/__init__.py
COPY --chown=0:0 --chmod=0444 mocks/llm_provider/__init__.py /app/mocks/llm_provider/__init__.py
COPY --chown=0:0 --chmod=0444 mocks/llm_provider/main.py /app/mocks/llm_provider/main.py
COPY --chown=0:0 --chmod=0444 mocks/llm_provider/models.py /app/mocks/llm_provider/models.py
COPY --chown=0:0 --chmod=0444 mocks/llm_provider/schemas.py /app/mocks/llm_provider/schemas.py

# Prevent non-root users from modifying application dependencies.
RUN chmod -R go-w /opt/venv /app

USER 10001:10001

# Verify that the non-root runtime user can import the application.
RUN --network=none python -c "from mocks.llm_provider.main import create_app; assert callable(create_app)"

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "mocks.llm_provider.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

# --- Host process definitions ------------------------------------------------
#
# Honcho starts these named processes from the repository root.
#
# Related files
#   - pyproject.toml declares the service entry points.
#
# Recipes
#   `just processes` starts all processes. Pass a name to select a process.

api: kop-api
relay: kop-relay
worker-telegram: kop-worker --channel telegram
worker-vk: kop-worker --channel vk

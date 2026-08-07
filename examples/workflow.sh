#!/usr/bin/env bash
set -Eeuo pipefail

# Beginner-safe local maintenance flow.
mani run status
mani run init
mani run plan
mani run update
./.mani/uv-fleet-report --action update
mani run retry

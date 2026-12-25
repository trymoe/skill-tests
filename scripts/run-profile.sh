#!/bin/sh
# Keep a failed fetch visible, but still write a result for every selected skill.
status=0
python -m skill_tests fetch "$@" || status=1
python -m skill_tests run "$@" --offline || status=1
exit "$status"

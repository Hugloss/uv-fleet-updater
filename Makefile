.PHONY: test check
check:
	bash -n install.sh uninstall.sh doctor.sh scripts/uv-fleet-updater.sh scripts/uv-fleet-report examples/workflow.sh
	python3 -S -m py_compile scripts/uv-fleet-report.py scripts/uv-fleet-inspect.py

test: check
	./tests/test.sh

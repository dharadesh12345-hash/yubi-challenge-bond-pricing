PY ?= python3
export PYTHONPATH := src

.PHONY: run test bench docker
run:      ## one command: price sample book, elasticity, benchmark (~15s)
	$(PY) -m bondengine demo
test:     ## full invariant suite (~15s)
	$(PY) -m pytest -q
bench:
	$(PY) -m bondengine bench -n 20000
docker:
	docker build -t yubi-bond . && docker run --rm yubi-bond

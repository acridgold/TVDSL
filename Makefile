PYTHON ?= python3
OUT ?= build

.PHONY: test test-all compile run runtime clean

test:
	$(PYTHON) -m pytest -q

test-all:
	$(PYTHON) -m pytest -q
	cd Hoare && $(PYTHON) -m pytest -q tests
	cd Verification && $(PYTHON) -m pytest -q

compile:
	$(PYTHON) -m funnyc compile examples/sqrt.funny -o $(OUT)
	$(PYTHON) -m funnyc compile examples/reverse.funny -o $(OUT)

run: compile
	java -cp $(OUT) sqrt 10

runtime:
	$(PYTHON) -m funnyc runtime --jar funny-runtime.jar

clean:
	rm -rf $(OUT) funny-runtime.jar .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

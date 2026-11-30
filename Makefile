.PHONY: build preview

build:
	python3 scripts/build.py

preview: build
	python3 -m http.server -d dist

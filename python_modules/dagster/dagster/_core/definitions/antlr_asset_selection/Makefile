generate:
	antlr4 -Dlanguage=Python3 -visitor AssetSelection.g4 -o generated
	galop -Dlanguage=Python3 -Dflavor=antlr AssetSelection.g4 -o generated
	python fix_imports.py
	ruff format
	cd ../../../../../../js_modules/ui-core && yarn generate-asset-selection

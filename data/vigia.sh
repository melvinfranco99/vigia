#!/bin/sh
# Lanzador de Vigía: el código vive en /usr/share/vigia para no depender de la versión de Python.
exec /usr/bin/python3 -c 'import sys; sys.path.insert(0, "/usr/share/vigia"); from vigia.app import main; sys.exit(main())' "$@"

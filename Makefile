.PHONY: test install

PREFIX ?= /usr/local

test:
	python3 -m unittest discover -s tests

install:
	install -D -m 0755 roles/drv-msi-thermal/files/msi-thermal $(DESTDIR)$(PREFIX)/bin/msi-thermal

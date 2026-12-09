.PHONY: test install uninstall

FILES := roles/drv-msi-thermal/files
SERVICES := roles/drv-msi-thermal/meta/services.yml
EXTENSION := msi-thermal@veen.world
BIN := /usr/local/bin/msi-thermal
CONFIG := /etc/msi-thermal.yml
TMPFILES := /usr/lib/tmpfiles.d/msi-thermal.conf
SYSTEMD := /etc/systemd/system
EXTENSIONS := /usr/share/gnome-shell/extensions
UNITS := limits guard

test:
	python3 -m unittest discover -s tests

install:
	install -D -m 0755 $(FILES)/msi_thermal.py $(DESTDIR)$(BIN)
	test -e $(DESTDIR)$(CONFIG) || python3 $(FILES)/msi_thermal.py config --services $(SERVICES) | install -D -m 0644 /dev/stdin $(DESTDIR)$(CONFIG)
	install -D -m 0644 $(FILES)/tmpfiles.conf $(DESTDIR)$(TMPFILES)
	$(foreach unit,$(UNITS),install -D -m 0644 $(FILES)/systemd/$(unit).service $(DESTDIR)$(SYSTEMD)/msi-thermal-$(unit).service;)
	install -D -m 0644 -t $(DESTDIR)$(EXTENSIONS)/$(EXTENSION) $(FILES)/gnome/$(EXTENSION)/metadata.json $(FILES)/gnome/$(EXTENSION)/extension.js $(FILES)/gnome/$(EXTENSION)/LICENSE
	test -n "$(DESTDIR)" || systemd-tmpfiles --create msi-thermal.conf
	test -n "$(DESTDIR)" || systemctl daemon-reload
	test -n "$(DESTDIR)" || systemctl enable --now $(UNITS:%=msi-thermal-%.service)
	@echo "GNOME: log out and in, then: gnome-extensions enable $(EXTENSION)"

uninstall:
	systemctl disable --now $(UNITS:%=msi-thermal-%.service)
	rm -f $(UNITS:%=$(SYSTEMD)/msi-thermal-%.service) $(BIN) $(TMPFILES)
	rm -rf $(EXTENSIONS)/$(EXTENSION) /run/msi-thermal
	systemctl daemon-reload

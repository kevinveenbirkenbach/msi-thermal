.PHONY: test install uninstall

FILES := roles/drv-msi-thermal/files
SERVICES := roles/drv-msi-thermal/meta/services.yml
EXTENSION := msi-thermal@veen.world
BIN := /usr/local/bin/msi-thermal
CONFIG := /etc/msi-thermal.yml
SYSTEMD := /etc/systemd/system
EXTENSIONS := /usr/share/gnome-shell/extensions
UNITS := msi-thermal-limits.service msi-thermal-guard.service

test:
	python3 -m unittest discover -s tests

install:
	install -D -m 0755 $(FILES)/msi-thermal $(DESTDIR)$(BIN)
	test -e $(DESTDIR)$(CONFIG) || python3 $(FILES)/msi-thermal config --services $(SERVICES) | install -D -m 0644 /dev/stdin $(DESTDIR)$(CONFIG)
	install -D -m 0644 $(FILES)/msi-thermal.tmpfiles $(DESTDIR)/usr/lib/tmpfiles.d/msi-thermal.conf
	install -D -m 0644 -t $(DESTDIR)$(SYSTEMD) $(addprefix $(FILES)/,$(UNITS))
	install -D -m 0644 -t $(DESTDIR)$(EXTENSIONS)/$(EXTENSION) $(FILES)/$(EXTENSION)/metadata.json $(FILES)/$(EXTENSION)/extension.js
	test -n "$(DESTDIR)" || systemd-tmpfiles --create msi-thermal.conf
	test -n "$(DESTDIR)" || systemctl daemon-reload
	test -n "$(DESTDIR)" || systemctl enable --now $(UNITS)
	@echo "GNOME: log out and in, then: gnome-extensions enable $(EXTENSION)"

uninstall:
	systemctl disable --now $(UNITS)
	rm -f $(addprefix $(SYSTEMD)/,$(UNITS)) $(BIN) /usr/lib/tmpfiles.d/msi-thermal.conf
	rm -rf $(EXTENSIONS)/$(EXTENSION) /run/msi-thermal
	systemctl daemon-reload

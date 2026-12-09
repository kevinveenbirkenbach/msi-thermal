import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const MODE_FILE = '/run/msi-thermal/mode';
const STATE_FILE = '/run/msi-thermal/state.json';
const POLL_SECONDS = 2;
const ICON = 'weather-windy-symbolic';
const MODES = [['auto', 'Auto'], ['on', 'On'], ['off', 'Off']];

function readJson(path) {
    try {
        const [, bytes] = Gio.File.new_for_path(path).load_contents(null);
        return JSON.parse(new TextDecoder().decode(bytes));
    } catch {
        return null;
    }
}

function writeMode(mode) {
    try {
        Gio.File.new_for_path(MODE_FILE).replace_contents(
            new TextEncoder().encode(`${mode}\n`), null, false, Gio.FileCreateFlags.NONE, null);
    } catch (error) {
        Main.notifyError('MSI Thermal', `Cannot write ${MODE_FILE}: ${error.message}`);
    }
}

const ThermalToggle = GObject.registerClass(
class ThermalToggle extends QuickMenuToggle {
    _init() {
        super._init({title: 'Cooler Boost', iconName: ICON, toggleMode: true});
        this.menu.setHeader(ICON, 'Cooler Boost');
        this._items = new Map(MODES.map(([mode, label]) => {
            const item = new PopupMenu.PopupMenuItem(label);
            item.connect('activate', () => writeMode(mode));
            this.menu.addMenuItem(item);
            return [mode, item];
        }));
        this.connect('clicked', () => writeMode(this.checked ? 'auto' : 'off'));
    }

    refresh(state) {
        const mode = state ? state.mode : null;
        this.checked = Boolean(mode) && mode !== 'off';
        this.subtitle = mode ? `${MODES.find(([key]) => key === mode)[1]} · ${Math.round(state.celsius)} °C` : 'Service not running';
        for (const [key, item] of this._items)
            item.setOrnament(key === mode ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
    }
});

const ThermalIndicator = GObject.registerClass(
class ThermalIndicator extends SystemIndicator {
    _init() {
        super._init();
        this._icon = this._addIndicator();
        this._icon.iconName = ICON;
        this._toggle = new ThermalToggle();
        this.quickSettingsItems.push(this._toggle);
    }

    refresh(state) {
        this._icon.visible = Boolean(state?.boost);
        this._toggle.refresh(state);
    }
});

export default class MsiThermalExtension extends Extension {
    enable() {
        this._indicator = new ThermalIndicator();
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        this._poll = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, POLL_SECONDS, () => {
            this._indicator.refresh(readJson(STATE_FILE));
            return GLib.SOURCE_CONTINUE;
        });
        this._indicator.refresh(readJson(STATE_FILE));
    }

    disable() {
        GLib.source_remove(this._poll);
        this._indicator.quickSettingsItems.forEach(item => item.destroy());
        this._indicator.destroy();
        this._indicator = null;
    }
}

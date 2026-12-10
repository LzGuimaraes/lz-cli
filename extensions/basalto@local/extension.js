import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

export default class BasaltoExtension extends Extension {
    enable() {
        this._button = new PanelMenu.Button(0, 'Basalto');
        this._button.add_child(new St.Icon({
            icon_name: 'preferences-system-symbolic',
            style_class: 'system-status-icon',
        }));
        const binary = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'basalto']);
        for (const [label, command] of [
            ['Central de comandos', 'launcher'],
            ['Centro de controle', 'gui'],
            ['Recortar tela', 'capture'],
        ]) {
            this._button.menu.addAction(label, () => {
                try {
                    Gio.Subprocess.new([binary, command], Gio.SubprocessFlags.NONE);
                } catch (error) {
                    Main.notifyError('Basalto', error.message);
                }
            });
        }
        Main.panel.addToStatusArea('basalto', this._button);
    }

    disable() {
        this._button?.destroy();
        this._button = null;
    }
}

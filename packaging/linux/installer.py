#!/usr/bin/python3 -I
"""Unprivileged UI for the KidOnTrack management helper."""
import argparse
import base64
import concurrent.futures
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import webbrowser

HELPER = '/usr/lib/kidontrack/manage'
LOCAL = 'http://localhost:8088'
FRENCH = os.environ.get('LC_ALL', os.environ.get('LC_MESSAGES', os.getenv('LANG', ''))).startswith('fr')


def t(en, fr):
    return fr if FRENCH else en


ACTIONS = {
    'install': ('Set up this computer', 'Installer sur cet ordinateur'),
    'share': ('Switch to private HTTPS', 'Passer en HTTPS privé'),
    'certificate': ('Export public certificate', 'Exporter le certificat public'),
    'renew': ('New first-parent code', 'Nouveau code du premier parent'),
    'backup': ('Back up family data', 'Sauvegarder les données familiales'),
    'list': ('List backup IDs', 'Voir les sauvegardes'),
    'restore': ('Restore a backup', 'Restaurer une sauvegarde'),
    'rotate': ('Renew the private HTTPS certificate', 'Renouveler le certificat HTTPS privé'),
    'update': ('Apply the installed update', 'Appliquer la mise à jour installée'),
}
ADDRESS = ('Use http://localhost:8088 for this computer only. To share, enter the private address of this server '
           '(e.g. https://192.168.1.25:8443) or your existing private HTTPS proxy address.',
           'Garde http://localhost:8088 pour cet ordinateur seul. Pour partager, indique l’adresse privée du serveur '
           '(ex. https://192.168.1.25:8443) ou celle de ton proxy HTTPS privé.')
ERRORS = {
    'origin': ('Check the address and port. Sharing requires HTTPS and a local-only installation.',
               'Vérifie l’adresse et le port. Le partage exige HTTPS et une installation locale.'),
    'collision': ('An installation or image already exists, or this server is not managed here. Keep all existing files.',
                  'Installation ou image existante, ou serveur non géré ici. Conserve les fichiers existants.'),
    'version': ('Install a newer approved package first.', 'Installe d’abord un paquet approuvé plus récent.'),
    'backup': ('Backup verification failed. Keep the data and check the backup ID.',
               'Échec de vérification. Garde les données et vérifie l’identifiant de sauvegarde.'),
    'integrity': ('Package integrity check failed.', 'Échec du contrôle d’intégrité du paquet.'),
    'arch': ('This package is for another processor.', 'Paquet incompatible avec ce processeur.'),
    'certificate': ('A verified private server certificate is required.', 'Certificat privé vérifié requis.'),
    'denied': ('Administrator authorization cancelled or unavailable.', 'Autorisation administrateur annulée ou indisponible.'),
    'engine': ('Action failed. Check Docker 28+, disk space, address and server status. Preserve existing files. See INSTALL-LINUX.',
               'Échec. Vérifie Docker 28+, l’espace libre, l’adresse et le serveur. Conserve les fichiers. Voir INSTALL-LINUX.'),
}


def prompt(action):
    if action == 'rotate':
        return t('Direct HTTPS only. A backup will be made. Export and verify the new certificate on every device before signing in again.',
                 'HTTPS direct uniquement. Une sauvegarde sera créée. Exporte et vérifie le nouveau certificat sur chaque appareil avant la reconnexion.')
    if action in ('install', 'share'):
        return t(*ADDRESS)
    if action == 'restore':
        return t('Enter the backup ID. This replaces current data and signs everyone out. A separate backup is made first.',
                 'Indique l’identifiant de sauvegarde. Les données actuelles seront remplacées et tous les comptes déconnectés. Une copie est créée avant la restauration.')
    if action == 'list':
        return t('Shows saved backup IDs in UTC order.', 'Affiche les sauvegardes enregistrées par date UTC.')
    if action == 'renew':
        return t('Only before creating the first parent. The previous code will stop working.',
                 'Uniquement avant la création du premier parent. L’ancien code ne fonctionnera plus.')
    if action == 'certificate':
        return t('Save the public certificate in a new file. Verify its fingerprint on each device before trusting it.',
                 'Enregistre le certificat public dans un nouveau fichier. Vérifie son empreinte sur chaque appareil avant de lui faire confiance.')
    return t('The server will stop briefly. Keep the backup ID in a safe place.',
             'Le serveur va s’arrêter brièvement. Garde l’identifiant de sauvegarde en lieu sûr.')


def approval(action, value):
    if action == 'rotate':
        return t('Replace the certificate? Every device will need to trust the new one.',
                 'Remplacer le certificat ? Il faudra approuver le nouveau sur chaque appareil.')
    if action == 'restore':
        return t('Replace current data with backup ', 'Remplacer les données actuelles par la sauvegarde ') + value + ' ?'
    if action in ('install', 'share') and value != LOCAL:
        return t('Allow access on your private network only? No public forwarding. ', 'Autoriser l’accès sur ton réseau privé uniquement ? Aucun accès public. ') + value
    return t(*ACTIONS[action]) + ' ?'


def request(action, value, graphical):
    # Paths and credentials never go through the privileged interface.
    # pkexec and sudo may log arguments. Reject pasted invitation links and
    # credentials here, before the independent checks by the privileged helper.
    if action in ('install', 'share') and value != LOCAL and not re.fullmatch(
            r'https://[a-z0-9.-]{1,253}(?::[0-9]{1,5})?', value):
        return {'error': 'origin'}
    if action == 'restore' and not re.fullmatch('[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}', value):
        return {'error': 'backup'}
    elevate = ['/usr/bin/pkexec'] if graphical or not Path('/usr/bin/sudo').exists() else ['/usr/bin/sudo', '--']
    command = [*elevate, HELPER, action]
    if action in ('install', 'share', 'restore'):
        command.append(value)
    try:
        completed = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=False)
        if not completed.stdout:
            return {'error': 'denied'}
        result = json.loads(completed.stdout)
        if completed.returncode and 'error' not in result:
            return {'error': 'engine'}
        return result
    except (OSError, ValueError):
        return {'error': 'denied'}


def display(result):
    if 'error' in result:
        return t(*ERRORS.get(result['error'], ERRORS['engine']))
    lines = []
    if 'backups' in result:
        return '\n'.join(result['backups']) or t('No backups.', 'Aucune sauvegarde.')
    if 'backup' in result:
        lines.append(t('Backup ID', 'Identifiant de sauvegarde') + '  ' + result['backup'])
    if 'code' in result:
        lines += [t('Private code for the first parent, valid for 24 hours. Enter it in KidOnTrack.',
                    'Code privé du premier parent, valable 24 h. Saisis-le dans KidOnTrack.'), result['code']]
    if 'certificate' in result:
        lines.append('SHA-256  ' + result['sha256'])
    elif 'qr_png' in result:
        lines.append('SHA-256  ' + result['fingerprint'])
    elif result['origin'].endswith(':8443') and result['origin'][8:9].isdigit():
        lines.append(t('Export the public certificate and verify trust before signing in. Never bypass a certificate warning.',
                       'Exporte le certificat public et vérifie la confiance avant la connexion. Ne contourne jamais un avertissement.'))
    lines.append(link(result))
    return '\n\n'.join(lines)


def link(result):
    return result['origin'] + ('/#setup' if 'code' in result else '/')


def save_certificate(path, result):
    with Path(path).open('xb') as out:
        out.write(base64.b64decode(result['certificate'], validate=True))


def terminal():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit(t('Use an interactive terminal.', 'Utilise un terminal interactif.'))
    for i, labels in enumerate(ACTIONS.values(), 1):
        print(i, t(*labels))
    selection = input('> ').strip()
    if selection not in map(str, range(1, len(ACTIONS) + 1)):
        return 1
    action = list(ACTIONS)[int(selection) - 1]
    print(prompt(action))
    value = ''
    if action in ('install', 'share', 'restore'):
        value = input('> ').strip() or (LOCAL if action == 'install' else '')
    if input(approval(action, value) + t(' [yes/no] ', ' [oui/non] ')).strip().lower() != t('yes', 'oui'):
        return 1
    result = request(action, value, False)
    print(display(result))
    if 'certificate' in result:
        save_certificate(input(t('New file path: ', 'Chemin du nouveau fichier : ')).strip(), result)
    return int('error' in result)


def local_addresses():
    import fcntl
    import ipaddress
    import socket
    import struct
    networks = [ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')]
    choices = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            for _, name in socket.if_nameindex():
                if not name.startswith(('en', 'eth', 'wl')):
                    continue
                try:
                    # Linux SIOCGIFADDR only reads the local interface configuration.
                    data = fcntl.ioctl(sock, 0x8915, struct.pack('256s', name.encode()[:15]))
                except OSError:
                    continue
                address = ipaddress.IPv4Address(data[20:24])
                if any(address in net for net in networks):
                    choices.add(f'https://{address}:8443')
    except OSError:
        return []
    return sorted(choices)


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title('KidOnTrack')
    root.minsize(480, 450)
    pane = ttk.Frame(root, padding=24)
    pane.pack(fill='both', expand=True)
    icon = tk.PhotoImage(file='/usr/share/icons/hicolor/512x512/apps/kidontrack.png').subsample(10)
    root.iconphoto(True, icon)
    ttk.Label(pane, text='   KidOnTrack', image=icon, compound='left',
              font=('Sans', 20, 'bold'), foreground='#15574b').pack(anchor='w', pady=(0, 20))
    ttk.Label(pane, text=t('Family server', 'Serveur familial'), font=('Sans', 12, 'bold')).pack(anchor='w')
    options = ttk.Combobox(pane, values=[t(*a) for a in ACTIONS.values()], state='readonly')
    options.pack(fill='x', pady=8)
    options.current(0)
    help_text = ttk.Label(pane, wraplength=440, justify='left')
    help_text.pack(anchor='w')
    field = ttk.Combobox(pane)
    field.pack(fill='x', pady=10)
    output = tk.Text(pane, width=52, height=13, wrap='word', padx=12, pady=10, state='disabled',
                     background='#eff8f5', foreground='#123938', relief='flat')
    buttons = ttk.Frame(pane)
    buttons.pack(fill='x', pady=(0, 10))
    output.pack(fill='both', expand=True)

    def report(message):
        output.configure(state='normal')
        output.delete('1.0', 'end')
        output.insert('1.0', message)
        output.configure(state='disabled')

    def select(_event=None):
        action = list(ACTIONS)[options.current()]
        help_text.configure(text=prompt(action))
        field.configure(state='normal')
        field.delete(0, 'end')
        field.configure(values=())
        if action == 'install':
            field.configure(values=[LOCAL, *local_addresses()])
            field.insert(0, LOCAL)
        elif action == 'share':
            # Offer only the selected machine's own private addresses, never scan peers.
            choices = local_addresses()
            field.configure(values=choices)
            if len(choices) == 1:
                field.set(choices[0])
        elif action not in ('share', 'restore'):
            field.configure(state='disabled')
        # Keep a first-use code visible while the parent exports the certificate.
        go.configure(state='disabled')

    def submit():
        action, value = list(ACTIONS)[options.current()], field.get().strip()
        if not messagebox.askyesno('KidOnTrack', approval(action, value), default='no'):
            return
        path = None
        if action == 'certificate':
            path = filedialog.asksaveasfilename(initialfile='KidOnTrack.cer')
            if not path:
                return
        for widget in (options, field, apply, go):
            widget.configure(state='disabled')
        root.protocol('WM_DELETE_WINDOW', lambda: None)
        status.configure(text=t('Working…', 'En cours…'))
        future = pool.submit(request, action, value, True)

        def finish():
            if not future.done():
                root.after(100, finish)
                return
            root.protocol('WM_DELETE_WINDOW', root.destroy)
            status.configure(text='')
            options.configure(state='readonly')
            apply.configure(state='normal')
            select()
            result = future.result()
            if action == 'certificate':
                if 'error' in result:
                    messagebox.showerror('KidOnTrack', display(result))
                    return
                try:
                    save_certificate(path, result)
                except OSError:
                    messagebox.showerror('KidOnTrack', t('Choose a new writable file.', 'Choisis un nouveau fichier accessible.'))
                    return
                messagebox.showinfo('KidOnTrack', display(result))
                return
            report(display(result))
            if 'qr_png' in result:
                card = tk.Toplevel(root)
                card.title('KidOnTrack')
                ttk.Label(card, text=t('Scan in KidOnTrack on your home Wi-Fi.',
                                      'Scanne avec KidOnTrack sur le Wi-Fi de la maison.'), padding=12).pack()
                card.image = tk.PhotoImage(data=result['qr_png'], format='png')
                ttk.Label(card, image=card.image).pack()
                ttk.Label(card, text=result['origin'], padding=8).pack()
                ttk.Label(card, text=result['fingerprint'], wraplength=360, padding=8).pack()
                ttk.Button(card, text=t('Close', 'Fermer'), command=card.destroy).pack(pady=8)
            if 'error' not in result and action != 'list':
                go.configure(state='normal', command=lambda: webbrowser.open(link(result)))
        finish()

    apply = ttk.Button(buttons, text=t('Continue', 'Continuer'), command=submit)
    apply.pack(side='left')
    go = ttk.Button(buttons, text=t('Open in browser', 'Ouvrir dans le navigateur'))
    go.pack(side='left', padx=8)
    status = ttk.Label(buttons)
    status.pack(side='right')
    options.bind('<<ComboboxSelected>>', select)
    select()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        root.mainloop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--terminal', action='store_true')
    parser.add_argument('--language', choices=('fr', 'en'))
    args = parser.parse_args()
    if args.language:
        FRENCH = args.language == 'fr'
    if os.geteuid() == 0:
        raise SystemExit(t('Start as your normal user.', 'Lance cet assistant avec ton compte habituel.'))
    if args.terminal:
        raise SystemExit(terminal())
    gui()

import argparse, getpass, sqlite3, re, tempfile
from contextlib import closing
from pathlib import Path
from . import db

def main():
    p=argparse.ArgumentParser(); s=p.add_subparsers(dest='command',required=True)
    a=s.add_parser('init-admin'); a.add_argument('--username',default='admin'); a.add_argument('--name',default='Parent')
    a=s.add_parser('reset-admin'); a.add_argument('username')
    a=s.add_parser('backup'); a.add_argument('path')
    a=s.add_parser('restore'); a.add_argument('path')
    a=s.add_parser('setup-code', help='Renew a pending first-installation code')
    a.add_argument('--generate', action='store_true')
    args=p.parse_args()
    if args.command=='setup-code':
        import secrets
        from .installation import renew
        code=secrets.token_hex(32) if args.generate else getpass.getpass('Code temporaire (au moins 12 caractères sans espace, valable 24 h) ')
        if not args.generate and code != getpass.getpass('Confirmer le code '):
            p.error('Les codes sont différents.')
        try:
            renew(code)
        except (ValueError, sqlite3.Error, OSError):
            p.error('Renouvellement impossible. Vérifiez le code et l’installation.')
        if args.generate:
            print(code)
        return
    if args.command in ('init-admin','reset-admin'):
        db.init()
        if not re.fullmatch(r'[A-Za-z0-9_.-]{3,40}',args.username): p.error('Identifiant: 3 à 40 caractères ASCII, chiffres, _ . -')
        pw=getpass.getpass('Mot de passe (12 caractères minimum) : ')
        if len(pw)<12 or len(pw)>128 or pw!=getpass.getpass('Confirmer : '): p.error('Mot de passe invalide ou différent')
        h=db.hash_password(pw)
        with db.tx(True) as c:
            if args.command=='init-admin':
                if c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): p.error('Base déjà initialisée; utiliser reset-admin si nécessaire')
                c.execute('INSERT INTO users(username,name,role,password_hash,created_at) VALUES(?,?,?,?,?)',(args.username,args.name,'parent',h,db.now()))
            else:
                u=c.execute("SELECT id FROM users WHERE username=? AND role='parent' AND active=1",(args.username,)).fetchone()
                if not u: p.error('Administrateur actif introuvable')
                c.execute('UPDATE users SET password_hash=? WHERE id=?',(h,u[0])); c.execute('DELETE FROM sessions WHERE user_id=?',(u[0],)); c.execute('DELETE FROM pairing_tokens WHERE user_id=? OR created_by=?',(u[0],u[0]))
        print('Compte administrateur prêt.')
    elif args.command=='backup':
        target=Path(args.path).resolve()
        if target.exists(): p.error('Le fichier cible existe déjà')
        if not db.DB.is_file(): p.error('Base de données introuvable')
        target.parent.mkdir(parents=True,exist_ok=True); db.backup_to(target); print('Sauvegarde:',target)
    elif args.command=='restore':
        # Must run with the app stopped. Preserve old DB via a separate backup before this command.
        srcpath=Path(args.path).resolve()
        if srcpath==db.DB or not srcpath.is_file(): p.error('Source invalide')
        db.DB.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.restore-', dir=db.DB.parent) as tmp:
            staged = Path(tmp) / 'restore.sqlite3'
            try:
                with closing(sqlite3.connect(srcpath.as_uri()+'?mode=ro', uri=True)) as src:
                    if src.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or src.execute('PRAGMA user_version').fetchone()[0] not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21):
                        p.error('Sauvegarde incompatible ou corrompue')
                    if src.execute('PRAGMA foreign_key_check').fetchone():
                        p.error('Clés étrangères invalides')
                    with closing(db.connect(staged)) as copy:
                        src.backup(copy)
                db.init(staged)
                with db.tx(True, path=staged) as copy:
                    if not copy.execute("""SELECT 1 FROM users u WHERE u.active=1 AND u.role='parent'
                            AND NOT EXISTS(SELECT 1 FROM scoped_parents p WHERE p.parent_id=u.id)""").fetchone():
                        p.error('Aucun administrateur actif')
                    db.invalidate_credentials(copy)
                with closing(db.connect(staged)) as copy, closing(db.connect()) as dst:
                    copy.backup(dst)
            except (sqlite3.Error,RuntimeError,ValueError):
                p.error('Impossible de restaurer cette sauvegarde SQLite')
        db.init()
        print('Restauration terminée. Sessions et jetons invalidés.')
if __name__=='__main__': main()

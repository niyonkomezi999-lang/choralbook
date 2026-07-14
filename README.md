# ChoralBook

ChoralBook est une application Android conçue pour aider les chorales à remplacer leurs cahiers physiques de chants par une bibliothèque numérique intelligente, autonome, structurée et synchronisée hors ligne.

## Fonctionnalités Principales (v1.0 & v2.0)
- **Offline First** : 100% fonctionnel hors ligne. Pas besoin d'accès Internet pour lire, éditer des chants ou organiser des programmes.
- **Rôles & Permissions** : Gestion locale d'accès (ADMIN, CHEF_MASTER, MEMBER).
- **Gestion des Chants** : Numérotation automatique unique, catégorisation, et différenciation visuelle automatique des refrains (en vert et en italique).
- **Programmes de Célébration** : Organisation ordonnée des chants par fonction liturgique (Entrée, Kyrie, Gloria, etc.) avec archivage automatique après la date de l'événement.
- **Synchronisation P2P Hors-Ligne** : Échange différentiel rapide de base de données à base de données via sockets TCP en réseau local (Wi-Fi/Bluetooth).
- **Fusion intelligente de paroles** : Comparaison et fusion de paroles bloc par bloc avec gestionnaire et résolveur de conflits.
- **Sauvegarde & Restauration** : Sauvegardes de sécurité locales de la base SQLite.

## Structure du Projet
```text
choralbook/
├── main.py                # Point d'entrée de l'application
├── requirements.txt       # Dépendances Python (Kivy, KivyMD)
├── buildozer.spec         # Configuration pour la compilation Android
│
├── app/
│   ├── core/              # Config, exceptions et constantes
│   ├── database/          # Connexions et schéma SQL
│   ├── models/            # Classes de données (Song, User, etc.)
│   ├── repositories/      # Requêtes et opérations de base de données (CRUD)
│   ├── services/          # Logique métier et permissions
│   ├── screens/           # Écrans KivyMD (Acceuil, Édition, Détail, Synchro, Paramètres)
│   ├── widgets/           # Widgets Kivy personnalisés (ChorusLabel, SongCard)
│   ├── sync/              # Moteur de comparaison, fusion et transport P2P
│   └── themes/            # Gestionnaire de thèmes (Sombre/Clair)
│
└── tests/                 # Scripts de tests unitaires et d'intégration
```

## Exécution locale
Pour exécuter l'application sur votre PC (Windows, macOS ou Linux) :

1. Installez les dépendances :
   ```bash
   pip install -r requirements.txt
   ```
2. Lancez l'application :
   ```bash
   python main.py
   ```

## Compilation Android (APK)
L'application utilise **Buildozer** pour la génération du package Android :
```bash
buildozer -v android debug
```
L'APK généré sera disponible dans le dossier `bin/`.

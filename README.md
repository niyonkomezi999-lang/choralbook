# ChoralBook

ChoralBook est une application Android conçue pour aider les chorales à remplacer leurs cahiers physiques de chants par une bibliothèque numérique intelligente, autonome, structurée et synchronisée hors ligne.

## Fonctionnalités Principales (v1.0 & v2.0)
- **Offline First** : 100% fonctionnel hors ligne. Pas besoin d'accès Internet pour lire, éditer des chants ou organiser des programmes.
- **Rôles & Permissions** : Gestion locale d'accès (ADMIN, CHEF_MASTER, MEMBER).
- **Gestion des Chants** : Numérotation automatique unique, catégorisation, et différenciation visuelle automatique des refrains (en vert et en italique).
- **Programmes de Célébration** : Organisation ordonnée des chants par fonction liturgique (Entrée, Kyrie, Gloria, etc.) avec archivage automatique après la date de l'événement.
- **Synchronisation P2P Hors-Ligne** : Wi-Fi Direct prioritaire, avec TCP dans le groupe P2P ; Bluetooth RFCOMM est le transport de secours. Une session QR temporaire et l'approbation du membre hôte protègent l'échange.
- **Fusion intelligente de paroles** : Comparaison et fusion de paroles bloc par bloc avec gestionnaire et résolveur de conflits.

### État et prérequis de la synchronisation mobile

- Sur Android, l'hôte crée un groupe Wi-Fi Direct et affiche un QR de session temporaire. Le membre qui rejoint scanne/colle ce QR, choisit le téléphone hôte détecté, puis l'hôte doit confirmer la demande.
- Wi-Fi Direct est prévu dès Android 8 (API 26). Il demande la localisation précise sur Android 8 à 12, ou l'autorisation « Appareils à proximité » sur Android 13+, et le service de localisation doit être activé pour découvrir les téléphones. Un refus ne bascule pas automatiquement vers Bluetooth.
- Si Wi-Fi Direct échoue et que Bluetooth est autorisé/activé, l'hôte écoute aussi en RFCOMM ; le membre peut basculer vers Bluetooth et choisir l'hôte dans la liste des appareils déjà appairés dans les réglages Android.
- Sur ordinateur et pour compatibilité avec les anciennes sessions, TCP reste disponible sur un réseau Wi-Fi partagé. Aucun transport ne requiert Internet.
- Les données sont comparées par UUID et version. Les paroles ne sont pas incluses dans le manifeste : seules leurs empreintes sont échangées avant le transfert différentiel.
- Les suppressions/restaurations de chants et les modifications de programmes ont leur propre version. Les conflits sont conservés dans le journal et peuvent être résolus depuis l'écran de synchronisation.
- La caméra du scanner QR demande l'autorisation Android au premier usage. Le décodage s'appuie sur OpenCV dans la compilation Android ; la saisie/copie reste disponible en secours. Les transports Android doivent encore être validés sur deux téléphones physiques.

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
│   ├── screens/           # Écrans KivyMD (Accueil, Édition, Détail, Synchro, Paramètres)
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
   python -m pip install -r requirements.txt
   ```
   Utilisez le même interpréteur Python pour installer les dépendances et lancer l'application.
   Sous Windows, si vous utilisez l'environnement du projet, vous pouvez appeler directement `.\venv\Scripts\python.exe` pour les deux commandes ci-dessous.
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

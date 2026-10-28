# ChoralBook — Guide & Spécifications Projet (Mémoire Permanente)

Ce fichier est chargé automatiquement pour toute nouvelle discussion sur ce projet. Il résume les 12 documents de spécification situés dans `C:\Users\DANIEL\Desktop\choralbook\projetEcrit`, le Design System (ChoralBook v3), et l'état d'avancement.

---

## 1. Contexte & Documents Sources (`projetEcrit/`)
Le dossier `C:\Users\DANIEL\Desktop\choralbook\projetEcrit` contient 12 documents de conception maîtres :
1. **Doc 1 — Vision** : Remplacement des cahiers papier, bibliothèque numérique 100% hors ligne (Offline First).
2. **Doc 2 — Cahier des charges** : Fonctionnalités F001 à F081 (gestion chants, blocs, chorales, synchronisation P2P).
3. **Doc 3 — Architecture logicielle** : Modulaire en couches (Screens/KV -> Services -> Repositories -> SQLite).
4. **Doc 4 — Base de données** : Schéma SQLite, UUID global invariant, `is_deleted` pour corbeille et sync.
5. **Doc 5 — Conception UI/UX** : Simplicité, pupitre/répétition, refrains en vert italique, mode sombre.
6. **Doc 6 — Synchronisation P2P** : Échange direct hors ligne via Wi-Fi Direct/Bluetooth/TCP, handshake par QR Code, fusion par bloc.
7. **Doc 7 — Rôles & Permissions** : ADMIN, CHEF_MASTER, MEMBER. Règle du dernier admin protégé.
8. **Doc 8 — Règles Métier** : RM001 à RM131 (numérotation continue sans réattribution des trous, favoris locaux non synchronisés, archivage auto des programmes).
9. **Doc 9 — Roadmap** : v1.0 (bibliothèque locale), v1.1 (favoris, historique, corbeille), v1.5 (chorales, membres, rôles), v2.0 (synchronisation P2P).
10. **Doc 10 — Guide de développement** : Séparation stricte Python / KV, PEP8, pagination mémoire, optimisation Android Buildozer.
11. **Doc 11 — Tests & Validation** : Tests unitaires et intégration (UUID, générateur de numéros, corbeille, fusion P2P).
12. **Doc 12 — Prompt Antigravity** : Consignes de génération originale pour Antigravity.

---

## 2. Design System ChoralBook v3 (Light Glass & Dark Velvet)
* **Violet Signature** : `#7C4DFF` (accents, onglet actif, boutons primaires) et `#7C3AED` (FAB).
* **Mode Clair ("Light Glass")** :
  - Fond écran : `(248/255, 250/255, 252/255, 1)` / `(0.98, 0.98, 1, 1)`
  - Cartes & En-têtes : Blanc pur `(1, 1, 1, 1)` ou verre 85-96%
  - Bordures : Gris fin 1dp `C_CARD_BORDER_LIGHT` (`#E2E8F0`)
  - Titres : `#0F172A` (`C_TITLE_LIGHT`), Textes secondaires : `#64748B` (`C_TEXT_MUTED_LIGHT`)
* **Mode Sombre ("Dark Velvet")** :
  - Fond écran : `(9/255, 10/255, 15/255, 1)`
  - Cartes & En-têtes : Surface velours `(18/255, 20/255, 29/255, 1)` (`#12141D`)
  - Bordures : Subtiles `C_CARD_BORDER_DARK` (`#252A3A` 60%)
  - Titres : `#F4F4F5` (`C_TITLE_DARK`), Textes secondaires : `#8A93A8` (`C_TEXT_MUTED_DARK`)
* **Liturgie & Paroles** :
  - Refrains : vert / violet dynamique (`get_chorus_color()`), en italique `[i]...[/i]`.
  - Couplets : numérotation ancrée en haut à gauche via `CoupletBlockWidget`.
* **Navigation** :
  - `LightGlassBottomNavBar` : Hauteur 72dp, radius `[24, 24, 0, 0]`, séparation sans trait dur.
  - AppBars : Hauteur 60dp (ou 80dp compact pour détail), bordure inférieure 1dp, bouton bascule thème (soleil/lune).

---

## 3. État d'avancement des Écrans
- [x] `home` (Chants, barre recherche capsule, filtres chips, FAB, drawer)
- [x] `song_detail` (AppBar 2 niveaux, actions, paroles liturgiques)
- [x] `song_edit` (Formulaire moderne, ajout de blocs dynamiques)
- [x] `song_reader` (Mode pupitre plein écran, zoom)
- [x] `programs` & `program_detail` / `program_edit` (Onglets À venir / Archives, cartes programmes)
- [x] `choir` & `members` (Chorale active, membres, rôles)
- [x] `sync` (Design System v3 : Onglets Hôte/Client, QR Code encadré, saisie IP/session avec collage rapide, gestionnaire de conflits stylisé)
- [ ] `settings` (Dernière page restante à styliser selon la charte)

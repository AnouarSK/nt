# MANUEL D'UTILISATION — Module Nation Sportive

## Gestion des Abonnements & Caisse — Odoo 19

**Version :** 19.0.1.0
**Auteur :** KJR TELECOM
**Date :** Mars 2026

---

# TABLE DES MATIÈRES

1. [Présentation générale](#1-présentation-générale)
2. [Architecture multi-société](#2-architecture-multi-société)
3. [Rôles et profils utilisateurs](#3-rôles-et-profils-utilisateurs)
4. [Configuration initiale](#4-configuration-initiale)
5. [Gestion des prospects (CRM)](#5-gestion-des-prospects-crm)
6. [Gestion des abonnements](#6-gestion-des-abonnements)
7. [Gestion de la Caisse](#7-gestion-de-la-caisse)
8. [Suivi des visites membres](#8-suivi-des-visites-membres)
9. [Facturation et échéances](#9-facturation-et-échéances)
10. [Paramétrage des produits](#10-paramétrage-des-produits)
11. [Cron & automatisations](#11-cron--automatisations)
12. [Annexes](#12-annexes)

---

# 1. PRÉSENTATION GÉNÉRALE

Le module **Nation Sportive** est une solution complète de gestion d'abonnements pour les salles de sport. Il couvre l'intégralité du parcours membre :

- **Prospection** → Création de leads CRM avec historique de prospection
- **Vente** → Sélection d'une offre d'abonnement en un clic
- **Encaissement** → Caisse intégrée avec suivi des paiements
- **Accès** → Gestion RFID et contrôle d'accès par zone/club
- **Suivi** → Échéances de paiement, détection automatique des impayés

### Périmètre fonctionnel

| Domaine | Fonctionnalité |
|---------|---------------|
| CRM | Prospects, visites commerciales, historique prospection |
| Vente | Offres d'abonnement, devis, abonnements récurrents |
| Caisse | Sessions, mouvements, encaissements, clôture |
| Membres | Fiches contact, cartes RFID, cartes famille |
| Visites | Entrée/sortie membres, historique de fréquentation |
| Facturation | Échéances, paiement en 4 fois, détection impayés |
| Automatisation | Cron quotidien de vérification des impayés |

---

# 2. ARCHITECTURE MULTI-SOCIÉTÉ

### Structure organisationnelle

```
CHAZAL (Société mère)
├── City Club (marque)
│   ├── VAL FLEURI
│   ├── HAY HASSANI
│   ├── AIN SEBAA
│   ├── LISSASFA
│   ├── ANFA
│   ├── ZERKTOUNI I / MOHAMMED 5 / ABDELMOUMEN
│   ├── ZERKTOUNI II
│   ├── EMILE ZOLA
│   ├── EL JADIDA
│   ├── TANGER I
│   ├── TANGER II
│   ├── TASSILA
│   ├── AGADIR H2
│   ├── RABAT H2
│   ├── OUJDA
│   └── GUELIZ
├── Unique Fitness (marque)
│   ├── ZENATA
│   ├── UNIQUE SOUISSI
│   ├── UNIQUE CALIFORNIE
│   └── UNIQUE JDC
└── UFC Gym (marque)
    └── (à venir)
```

### Facturation via la société mère

Toutes les filiales ont l'option **« Facturation via société mère »** activée. Cela signifie que les factures sont émises au nom de **CHAZAL**, mais la vente et l'encaissement se font au niveau du **club**.

> **Important :** Le caissier doit avoir CHAZAL dans ses sociétés autorisées pour pouvoir consulter les factures.

---

# 3. RÔLES ET PROFILS UTILISATEURS

### Tableau des profils

| Profil | Périmètre | Principales responsabilités |
|--------|-----------|---------------------------|
| **Administrateur opérationnel (DSI)** | Tous les clubs | Création utilisateurs, gestion catalogue produits, configuration des offres |
| **Caissier** | Son club | Encaissements, création prospects, ventes, clôture caisse, cartes membres |
| **Superviseur caisse – Clôture** | Tous les clubs (siège) | Rapprochement des caisses, impression clôtures, régularisation impayés |
| **Superviseur caisse – Réclamations** | Tous les clubs (siège) | Réclamations membres (modifier infos, supprimer photo, réinitialiser RFID) |
| **Manager club** | Son club | KPIs du club, comptabilité, facturation |
| **Commercial** | Son club | Liste prospects, recherche membres, visites commerciales |
| **Téléconseiller** | Siège | Prospects globaux, qualification rendez-vous |
| **Superviseur call center** | Siège | Campagnes prospection, affectation leads, KPIs CRM |
| **Responsable régional** | Plusieurs clubs | Dashboard KPIs ventes |
| **Directeur des ventes** | Tous les clubs | Dashboards ventes & CRM, objectifs par club/commercial |
| **Top Management** | Tous les clubs | Dashboards KPIs en lecture seule |

### Création d'un utilisateur

1. Aller dans **Paramètres → Utilisateurs & Sociétés → Utilisateurs**
2. Cliquer **Nouveau**
3. Renseigner le nom, l'email
4. Dans l'onglet **Droits d'accès**, section **Nation Sportive** :
   - Sélectionner le profil approprié (ex : « Caissier (Club) »)
5. Dans l'onglet **Sociétés autorisées** :
   - Ajouter le **club** de l'utilisateur
   - Ajouter **CHAZAL** (nécessaire pour la facturation)
   - Définir le club comme **société par défaut**
6. **Enregistrer**

> **Attention :** Sans CHAZAL dans les sociétés autorisées, le caissier ne pourra pas consulter les factures.

---

# 4. CONFIGURATION INITIALE

## 4.1 Configuration des sociétés (clubs)

**Menu :** Paramètres → Sociétés

Pour chaque club, vérifier les champs suivants :

| Champ | Description | Exemple |
|-------|------------|---------|
| **Abréviation** | Code court du club | NS-VFL |
| **Type de club** | Premium ou Indéfini | premium |
| **Marque** | Enseigne commerciale | City Club / Unique / UFC Gym |
| **Facturation via société mère** | Facturer au nom de CHAZAL | Coché |
| **ICE** | Identifiant Commun de l'Entreprise (15 chiffres) | 001592800000029 |
| **RC** | Registre du Commerce | 319115 |

### Zones d'accès

Chaque club peut définir ses **zones d'accès** (espaces auxquels les membres ont accès selon leur abonnement).

**Menu :** Caisse → Configuration → Zones

Exemples de zones :
- MUSCULATION
- CARDIO
- PISCINE
- SPA
- COURS COLLECTIFS

## 4.2 Configuration des produits d'abonnement

**Menu :** Ventes → Configuration → Produits

Les produits d'abonnement sont pré-configurés. Chaque produit définit :

| Champ | Description |
|-------|------------|
| **Facture récurrente** | Coché pour les abonnements |
| **Périmètre d'accès** | Local (1 club) / Marque / Multi-marque / Tous |
| **Type d'accès club** | Local ou Multiclub |
| **Segment** | Standard / Kids / Famille |

### Produits pré-configurés

**Abonnements locaux (1 club) :**
- Abonnement Local Standard
- Séance d'essai
- Abonnement Local Famille (4 personnes)
- Abonnement Local Kids

**Abonnements multiclub (même marque) :**
- Abonnement Multiclub Standard
- Abonnement Multiclub Famille
- Abonnement Multiclub Kids

**Cartes premium (inter-marques) :**
- UFC Card (UFC + City Club)
- Unique Card (UFC + City Club + Unique)
- Champion Card (toutes les marques)

**Options (non récurrentes) :**
- Coaching 5 / 10 / 20 / 30 / 40 séances
- Assurance (100 DH)
- Réédition carte (100 DH)
- Transfert (400 DH)

## 4.3 Listes de prix

Trois listes de prix sont pré-configurées, une par marque :

| Liste de prix | Marque |
|--------------|--------|
| City Club | city_club |
| Unique Fitness | unique |
| UFC Gym | ufc_gym |

> **Automatique :** La liste de prix est sélectionnée automatiquement en fonction de la marque du club lors du choix de l'offre.

## 4.4 Plans d'abonnement

| Plan | Durée |
|------|-------|
| 1 semaine | 7 jours |
| 1 mois | 1 mois |
| 3 mois | 3 mois |
| 6 mois | 6 mois |
| 12 mois | 12 mois |
| 24 mois | 24 mois |

## 4.5 Conditions de paiement

**Paiement en 4 fois :** 4 versements de 25% chacun, espacés de 3 mois.

| Échéance | Pourcentage | Délai |
|----------|------------|-------|
| 1ère | 25% | Immédiat |
| 2ème | 25% | 90 jours |
| 3ème | 25% | 180 jours |
| 4ème | 25% | 270 jours |

## 4.6 Offres d'abonnement

**Menu :** Caisse → Configuration → Offres d'abonnement

Les offres sont le point central de la simplification. Une offre combine :
- Un **produit d'abonnement**
- Un **plan** (durée)
- Une **condition de paiement** (optionnelle)

### Offres pré-configurées

| Offre | Produit | Durée | Paiement |
|-------|---------|-------|----------|
| Local Standard 12 mois | Abo Local Standard | 12 mois | 4 fois |
| Local Standard 24 mois | Abo Local Standard | 24 mois | 4 fois |
| Séance d'essai 1 mois | Abo Local Essai | 1 mois | — |
| Local Famille 12 mois | Abo Local Famille | 12 mois | 4 fois |
| Local Kids 12 mois | Abo Local Kids | 12 mois | 4 fois |
| Multiclub Standard 1 semaine | Abo Multiclub Standard | 1 semaine | — |
| Multiclub Standard 1 mois | Abo Multiclub Standard | 1 mois | — |
| Multiclub Standard 3 mois | Abo Multiclub Standard | 3 mois | — |
| Multiclub Standard 12 mois | Abo Multiclub Standard | 12 mois | 4 fois |
| Multiclub Standard 24 mois | Abo Multiclub Standard | 24 mois | 4 fois |
| Multiclub Famille 12 mois | Abo Multiclub Famille | 12 mois | 4 fois |
| Multiclub Kids 3 mois | Abo Multiclub Kids | 3 mois | — |
| Multiclub Kids 12 mois | Abo Multiclub Kids | 12 mois | 4 fois |
| UFC Card 12 mois | UFC Card | 12 mois | 4 fois |
| Unique Card 12 mois | Unique Card | 12 mois | 4 fois |
| Champion Card 12 mois | Champion Card | 12 mois | 4 fois |

### Créer une nouvelle offre

1. Aller dans **Caisse → Configuration → Offres d'abonnement**
2. Cliquer **Nouveau**
3. Remplir :
   - **Nom** : Nom commercial de l'offre
   - **Produit** : Sélectionner le produit d'abonnement
   - **Plan** : Sélectionner la durée
   - **Condition de paiement** : Sélectionner si paiement en plusieurs fois
   - **Séquence** : Ordre d'affichage
4. **Enregistrer**

> **Note :** Les champs « Périmètre d'accès » et « Type d'accès club » sont automatiquement hérités du produit sélectionné.

---

# 5. GESTION DES PROSPECTS (CRM)

## 5.1 Création d'un prospect

**Menu :** CRM → Pipeline

### Création rapide (Kanban)

1. Cliquer **+** dans une colonne du pipeline
2. Remplir :
   - **Contact** : Nom du prospect
   - **Club** : Club de rattachement (renommé depuis « Société »)
3. Cliquer **Ajouter**

### Création détaillée (Formulaire)

1. Cliquer **Nouveau** dans le pipeline
2. Remplir les champs obligatoires :

| Champ | Description | Obligatoire |
|-------|------------|------------|
| **Prénom / Nom** | Identité du prospect | Oui |
| **Date de naissance** | Pour vérification d'âge | Oui |
| **Civilité** | Mr. ou Mme | Oui |
| **CIN** | Carte d'Identité Nationale | Non |
| **Source d'acquisition** | Comment le prospect nous a connus | Oui |
| **Centres d'intérêt** | Sports et activités souhaités | Oui |
| **Commercial** | Vendeur assigné | Non |

### Sources d'acquisition disponibles

Affichage Urbain, Bouche à oreille, Convention B&B, Flyers, Parrainage, Radio, SMS Promotionnel, Télévision, Facebook, LinkedIn, Avito, Real Time Bidding, Google Display Network, Google Search, Presse digitale

### Centres d'intérêt disponibles

Musculation, Fitness, Cardio Training, Perte de poids, Prise de masse, Cross Training, HIIT, Yoga, Pilates, Bien-être, Remise en forme, Coaching personnel, Préparation physique, Santé et forme, Lifestyle sportif

## 5.2 Historique de prospection

Chaque lead dispose d'un onglet **« Historique Prospection »** qui trace toutes les interactions :

### Enregistrer une action de prospection

**Option 1 :** Via le bouton **« Visite Commerciale »** en haut du formulaire lead

1. Ouvrir le lead
2. Cliquer **Visite Commerciale**
3. Remplir le formulaire :
   - **Commercial** : Qui a effectué l'action
   - **Action** : Type d'action (voir ci-dessous)
   - **Notes** : Détail de l'échange
   - **Date prochaine action** : Prochain suivi planifié
   - **État** : Brouillon / Réalisé / Annulé
   - **Statut supplémentaire** : Ne répond pas / Non abouti (faux numéro)
4. Cliquer **Valider**

**Option 2 :** Directement dans l'onglet Historique Prospection (édition en ligne)

### Types d'actions

| Action | Icône | Description |
|--------|-------|------------|
| **Visite** | Vert | Visite physique au club |
| **Appel** | Orange | Appel téléphonique |
| **Email** | Bleu | Email envoyé |
| **SMS** | Rouge | SMS envoyé |
| **Rendez-vous** | Bleu foncé | Rendez-vous planifié |

## 5.3 Conversion d'un prospect en client

Lorsque le prospect est converti en opportunité gagnée :
- Un **contact** (res.partner) est créé automatiquement
- Les champs **date de naissance, civilité, source d'acquisition, centres d'intérêt et CIN** sont transférés vers la fiche contact
- Le contact est prêt pour la création d'abonnement

---

# 6. GESTION DES ABONNEMENTS

## 6.1 Créer un abonnement (Devis)

**Menu :** Ventes → Devis

1. Cliquer **Nouveau**
2. Renseigner le **Client** (le contact créé depuis le CRM)
3. **Sélectionner l'offre** dans le champ **« Offre »** (en gras)

### Ce que l'offre remplit automatiquement

Lorsque vous sélectionnez une offre, les champs suivants sont remplis automatiquement :

| Champ | Valeur automatique |
|-------|-------------------|
| **Plan récurrent** | Durée de l'offre (ex : 12 mois) |
| **Liste de prix** | Selon la marque du club (City Club / Unique / UFC) |
| **Date de début** | Aujourd'hui, ou lendemain de fin du dernier abonnement actif |
| **Date de fin** | Calculée automatiquement (début + durée du plan) |
| **Club d'accès** | Le club actuel (si offre locale) |
| **Condition de paiement** | Paiement en 4 fois (si applicable) |
| **Ligne de produit** | Le produit d'abonnement est ajouté aux lignes de commande |

> **Simplification :** Le caissier n'a plus besoin de choisir manuellement le plan, la liste de prix, ou le produit. Tout est déterminé par l'offre.

### Ajouter des options

Vous pouvez ajouter des lignes supplémentaires dans les lignes de commande :
- Coaching (5, 10, 20, 30, 40 séances)
- Assurance
- Réédition de carte
- Transfert

## 6.2 Onglet Abonnement

L'onglet **« Abonnement »** du devis contient :

### Zones d'accès
Les zones d'accès autorisées pour cet abonnement (ex : Musculation, Cardio, Piscine).

### Membres famille (cartes)

Pour les abonnements **Famille**, vous pouvez ajouter jusqu'à **4 membres** :

| Champ | Description |
|-------|------------|
| Nom | Nom de famille |
| Prénom | Prénom |
| Téléphone | Numéro de contact |
| Email | Adresse email |
| Date de naissance | Date de naissance |
| CIN | Carte d'Identité Nationale |
| Contact | Contact créé (auto) |
| Code RFID | Code de la carte (auto) |

**Créer le contact d'un membre :**
1. Remplir les informations du membre
2. Cliquer le bouton **« Créer contact »** (icône utilisateur +)
3. Un contact est créé avec un code RFID unique
4. Le bouton **« Générer cartes famille »** en haut du formulaire permet de créer tous les contacts d'un coup

## 6.3 Confirmation du devis

1. Cliquer **Confirmer**
2. Le devis devient un **bon de commande**
3. L'abonnement passe en statut **« En attente »** (subscription_state = paused)

> **Pré-requis :** Une session de caisse doit être ouverte pour le club. Sans cela, la confirmation est bloquée.

## 6.4 Facturation et paiement

1. Depuis le bon de commande, cliquer **Créer la facture**
2. Ouvrir la facture et cliquer **Confirmer**
3. Cliquer **Enregistrer un paiement**
4. Sélectionner le mode de paiement (espèces, carte, etc.)
5. Valider le paiement

### Après le paiement

- Le paiement passe directement au statut **« Payé »** (pas « en cours de traitement »)
- L'abonnement passe automatiquement au statut **« En cours »** (subscription_state = in_progress)
- Le champ `x_subscription_active` passe à **Vrai** si :
  - Le seuil de paiement est atteint (1ère échéance si paiement en 4 fois, ou montant total sinon)
  - La date du jour est dans la période de validité (entre date début et date fin)

## 6.5 Statuts d'abonnement

| Statut | Code | Signification |
|--------|------|---------------|
| **En attente** | 4_paused | Confirmé mais pas encore payé |
| **En cours** | 3_progress | Payé et actif |
| **Pausé** | 4_paused | Suspendu pour impayé |

### Transitions automatiques

```
Confirmation → En attente (4_paused)
     ↓ Paiement
En cours (3_progress)
     ↓ Impayé détecté (cron)
Pausé (4_paused)
     ↓ Régularisation
En cours (3_progress)
```

---

# 7. GESTION DE LA CAISSE

## 7.1 Vue d'ensemble

**Menu :** Caisse

La caisse est le point central des opérations quotidiennes du club. Chaque club dispose d'une ou plusieurs caisses, et chaque caissier ouvre une session de travail.

## 7.2 Ouvrir une session

1. Aller dans **Caisse → Sessions**
2. Cliquer **Nouveau**
3. Remplir :
   - **Caisse** : Sélectionner la caisse (auto-sélectionnée si une seule)
   - **Montant d'ouverture** : Le montant en espèces dans le tiroir-caisse
4. **Enregistrer**

> **Règle :** Une seule session peut être ouverte par caisse à la fois.

## 7.3 Opérations en cours de session

### Encaissements

Les paiements effectués via les factures d'abonnement sont automatiquement liés à la session de caisse active. Chaque paiement crée un mouvement de caisse.

### Versements et retraits manuels

Pour enregistrer un mouvement manuel (ex : dépôt en banque, approvisionnement) :

1. Depuis la session ouverte, cliquer **Versement** ou **Retrait**
2. Remplir :
   - **Montant** : Montant de l'opération
   - **Motif** : Raison du mouvement
3. **Confirmer**

### Résumé par journal

La session affiche un récapitulatif des encaissements par mode de paiement :

| Journal | Entrées | Sorties | Net |
|---------|---------|---------|-----|
| Espèces | 5 000 | 0 | 5 000 |
| Carte bancaire | 12 000 | 0 | 12 000 |
| Chèque | 3 000 | 0 | 3 000 |

Le bouton **« Recalculer récapitulatif »** permet de mettre à jour ce tableau.

## 7.4 Clôture de session

### Clôture automatique

1. Cliquer **Fermer la session**
2. Le montant de fermeture est automatiquement calculé = montant attendu

### Clôture manuelle (avec comptage)

1. Cliquer **Fermer (comptage)**
2. Saisir le **montant réellement compté** dans le tiroir-caisse
3. L'écart est calculé automatiquement :
   - **Différence** = Montant compté – Montant attendu
4. Si écart, renseigner la **raison de l'écart**
5. **Confirmer la fermeture**

### Montants attendus

| Champ | Calcul |
|-------|--------|
| **Montant attendu (espèces)** | Ouverture + Entrées espèces – Sorties espèces |
| **Montant attendu (total)** | Ouverture + Toutes entrées – Toutes sorties |

## 7.5 Validation de session

Après fermeture, un **Superviseur caisse (Clôture)** peut **valider** la session :

1. Ouvrir la session fermée
2. Cliquer **Valider**
3. La session passe en statut **« Validée »**

> **Important :** Seuls les utilisateurs avec le profil « Superviseur caisse – Clôture » peuvent valider.

## 7.6 Suivi des ventes

Chaque session affiche un **compteur de commandes** lié. Cliquer dessus pour voir toutes les commandes passées pendant la session.

---

# 8. SUIVI DES VISITES MEMBRES

## 8.1 Enregistrer une entrée

**Menu :** Contacts → (sélectionner le membre)

1. Ouvrir la fiche du membre
2. Cliquer **Marquer entrée**
3. Remplir :
   - **Club** : Club où le membre entre
   - **Date d'entrée** : Pré-remplie (maintenant)
   - **Note** : Commentaire optionnel
4. **Confirmer**

## 8.2 Enregistrer une sortie

1. Ouvrir la fiche du membre
2. Cliquer **Marquer sortie**
3. Le système affiche l'heure d'entrée en cours
4. La **date de sortie** est pré-remplie
5. **Confirmer**

## 8.3 Historique des visites

Le compteur **« Visites »** sur la fiche contact affiche le nombre total de visites. Cliquer dessus pour voir l'historique complet avec :

- Date et heure d'entrée
- Date et heure de sortie
- Durée de la visite
- Club visité
- Utilisateur qui a enregistré l'entrée/sortie

---

# 9. FACTURATION ET ÉCHÉANCES

## 9.1 Onglet Abonnement sur la facture

Chaque facture liée à un abonnement affiche un onglet **« Abonnement »** avec :

### Informations d'échéance

| Champ | Description |
|-------|------------|
| **Prochaine échéance** | Date du prochain paiement dû |
| **Montant prochaine échéance** | Montant à payer |
| **Échéance en retard** | Indicateur rouge si la date est dépassée |
| **Échéances payées** | Nombre d'échéances déjà réglées / total |

### Tableau détaillé des échéances

Le tableau affiche chaque ligne d'échéance avec un code couleur :

| Couleur | Signification |
|---------|---------------|
| **Rouge** | Échéance en retard (date dépassée, non payée) |
| **Vert** | Échéance payée (montant lettré) |
| **Gris** | Échéance future |

Colonnes du tableau :
- **Date d'échéance** : Date à laquelle le paiement est dû
- **Débit** : Montant initial dû
- **Crédit** : Montant payé
- **Reste à payer** : Montant encore dû
- **Lettré** : Oui si le paiement a été rapproché

### Exemple : Paiement en 4 fois d'un abonnement à 4 000 DH

| Date échéance | Débit | Crédit | Reste | Lettré |
|---------------|-------|--------|-------|--------|
| 01/03/2026 | 1 000 | 1 000 | 0 | Oui |
| 01/06/2026 | 1 000 | 0 | 1 000 | Non |
| 01/09/2026 | 1 000 | 0 | 1 000 | Non |
| 01/12/2026 | 1 000 | 0 | 1 000 | Non |

## 9.2 Vue liste des factures

La vue liste des factures affiche deux colonnes supplémentaires :
- **Prochaine échéance** : Date du prochain paiement
- **En retard** : Badge si l'échéance est dépassée

Cela permet de repérer rapidement les factures nécessitant un suivi.

---

# 10. PARAMÉTRAGE DES PRODUITS

## 10.1 Configurer un produit d'abonnement

**Menu :** Ventes → Produits

Pour chaque produit d'abonnement, configurer :

### Onglet principal

| Champ | Valeur |
|-------|--------|
| **Facture récurrente** | Coché |
| **Type de produit** | Service |

### Onglet Accès

| Champ | Options | Description |
|-------|---------|------------|
| **Périmètre d'accès** | Local / Marque / Multi-marque / Tous | Quels clubs sont accessibles |
| **Type d'accès club** | Local / Multiclub | Restreint à un club ou accès libre |
| **Segment d'abonnement** | Standard / Kids / Famille | Catégorie de l'offre |
| **Marques autorisées** | (si Multi-marque) | Marques ayant accès |

### Règles d'accès par périmètre

| Périmètre | Accès |
|-----------|-------|
| **Local** | Uniquement le club de souscription |
| **Marque** | Tous les clubs de la même marque |
| **Multi-marque** | Clubs des marques sélectionnées |
| **Tous** | Tous les clubs sans restriction |

---

# 11. CRON & AUTOMATISATIONS

## 11.1 Vérification quotidienne des impayés

**Nom :** Vérification échéances impayées
**Fréquence :** Quotidienne
**Modèle :** sale.order
**Méthode :** `_cron_check_overdue_installments()`

### Fonctionnement

Chaque jour, le système vérifie automatiquement :

1. **Abonnements en cours** (subscription_state = '3_progress') :
   - Si une échéance de facture est **en retard** (date dépassée et non payée)
   - → L'abonnement passe en **pause** (4_paused)
   - → `x_subscription_active` passe à **Faux**

2. **Abonnements en pause** (subscription_state = '4_paused') :
   - Si toutes les échéances en retard ont été **régularisées**
   - → L'abonnement repasse **en cours** (3_progress)
   - → `x_subscription_active` passe à **Vrai**

### Conséquence pour le membre

Un membre avec un abonnement en pause :
- N'a **plus accès** au(x) club(s)
- Le champ `x_subscription_active` est à **Faux**
- L'accès est restauré automatiquement dès régularisation du paiement

---

# 12. ANNEXES

## A. Carte RFID

Chaque membre reçoit un code RFID unique au format `RFID-XXXXXXXXXX` (10 caractères hexadécimaux). Ce code est :
- Généré automatiquement à la création du contact
- Affiché sur la fiche contact
- Utilisé pour le contrôle d'accès

## B. Raccourcis clavier / navigation

| Action | Navigation |
|--------|-----------|
| Ouvrir la caisse | Menu Caisse → Sessions |
| Voir les offres | Caisse → Configuration → Offres d'abonnement |
| Voir les zones | Caisse → Configuration → Zones |
| Créer un prospect | CRM → Pipeline → Nouveau |
| Créer un abonnement | Ventes → Devis → Nouveau |
| Chercher un membre | Contacts → Recherche par nom, RFID ou CIN |

## C. Résolution de problèmes courants

| Problème | Cause probable | Solution |
|----------|---------------|----------|
| « Aucune session de caisse ouverte » | Pas de session ouverte pour le club | Ouvrir une session dans Caisse → Sessions |
| « Enregistrements top secrets » (multi-société) | CHAZAL manquant dans les sociétés autorisées | Ajouter CHAZAL aux sociétés de l'utilisateur |
| Abonnement reste « En attente » après paiement | Paiement non validé ou montant insuffisant | Vérifier que le paiement couvre la 1ère échéance |
| Offre non disponible | Produit ou plan archivé | Vérifier que le produit et le plan sont actifs |
| Facture sans onglet Abonnement | Facture non liée à un abonnement | Normal pour les factures hors abonnement |

## D. Glossaire

| Terme | Définition |
|-------|-----------|
| **Offre** | Combinaison pré-configurée d'un produit + plan + condition de paiement |
| **Plan** | Durée d'un abonnement (1 semaine à 24 mois) |
| **Marque** | Enseigne commerciale (City Club, Unique, UFC Gym) |
| **RFID** | Radio-Frequency Identification — technologie de carte d'accès |
| **CIN** | Carte d'Identité Nationale |
| **ICE** | Identifiant Commun de l'Entreprise (fiscal) |
| **Caisse** | Point d'encaissement physique du club |
| **Session** | Période de travail d'un caissier (ouverture → clôture) |
| **Échéance** | Date à laquelle un paiement est dû |
| **Lettrage** | Rapprochement d'un paiement avec une ligne de facture |
| **x_subscription_active** | Indicateur technique : abonnement valide et payé |

---

*Document généré pour la formation des équipes Nation Sportive — Mars 2026*
*Module développé par KJR TELECOM — www.kjr-telecom.com*

# Manuel Utilisateur — Nation Sportive & Meta Campaign Manager
**Version 19.0.1 — KJR TELECOM**

---

## Table des matières

1. [Introduction](#1-introduction)
2. [Rôles et droits d'accès](#2-rôles-et-droits-daccès)
3. [Gestion des Clients (Partenaires)](#3-gestion-des-clients-partenaires)
4. [Gestion des Abonnements](#4-gestion-des-abonnements)
5. [Signature du Contrat d'Adhésion](#5-signature-du-contrat-dadhésion)
6. [Facturation & Paiement](#6-facturation--paiement)
7. [Caisse (Gestion de caisse)](#7-caisse-gestion-de-caisse)
8. [CRM & Prospection](#8-crm--prospection)
9. [Contrôle des Accès / Visites](#9-contrôle-des-accès--visites)
10. [Cartes Membres & RFID](#10-cartes-membres--rfid)
11. [Module Meta Campaign Manager](#11-module-meta-campaign-manager)
12. [Rapports disponibles](#12-rapports-disponibles)
13. [Configuration & Administration](#13-configuration--administration)
14. [FAQ & Résolution de problèmes](#14-faq--résolution-de-problèmes)

---

## 1. Introduction

La plateforme **Nation Sportive** est construite sur Odoo 19 et couvre l'ensemble du cycle de vie d'un membre d'un club sportif :

| Étape | Module |
|---|---|
| Acquisition de prospects (publicités Meta) | Meta Campaign Manager |
| Conversion en opportunité / RDV | CRM & Prospection |
| Création de l'abonnement | Gestion des Abonnements |
| Signature du contrat | Signature Électronique |
| Encaissement | Caisse / Paiement |
| Envoi automatique du contrat + reçu | Email automatique |
| Suivi des accès | Contrôle des visites |
| Fidélisation | Carte membre / RFID |

---

## 2. Rôles et droits d'accès

### 2.1 Tableau des profils

| Profil | Ce qu'il peut faire |
|---|---|
| **Administrateur opérationnel (DSI)** | Tout : créer utilisateurs, produits, offres, caisses, clubs |
| **Caissier (Club)** | Encaisser, créer devis, ouvrir/fermer la caisse de son club |
| **Superviseur Caisse (Siège)** | Clôturer, rapprocher, annuler paiements sur tous les clubs |
| **Contrôle Caisse (Siège)** | Consulter toutes les caisses (lecture + contrôle) |
| **Manager (Club)** | KPIs, facturation, devis du club |
| **Commercial** | Prospects globaux, visites commerciales, CRM |
| **Téléconseiller** | Consulter prospects, créer opportunités, prendre RDV |
| **Superviseur Call Center** | Campagnes, tableau de bord TC, assignation de leads |
| **Responsable Campagnes Meta** | Créer/gérer campagnes, importer CSV, assigner leads |
| **Responsable Régional** | Tableau de bord ventes, plusieurs clubs |
| **Directeur des Ventes** | KPIs ventes/CRM globaux |
| **Top Management** | Tableaux de bord en lecture seule |

> **Règle importante :** Un **Caissier** ne voit que son propre club. Il ne peut ni créer une caisse, ni accéder aux données d'un autre club.

---

## 3. Gestion des Clients (Partenaires)

### 3.1 Créer un nouveau membre

**Menu :** Contacts → Nouveau

| Champ | Obligatoire | Description |
|---|---|---|
| Nom de famille | Oui | Lastname |
| Prénom | Non | Firstname |
| CIN | Non (contrôlé) | Carte d'identité nationale — doit être unique |
| Date de naissance | Non | Format JJ/MM/AAAA |
| Téléphone | Non (contrôlé) | Format marocain : 0XXXXXXXXX (05/06/07 + 8 chiffres) |
| Email | Non | Adresse email pour les envois automatiques |
| Ville | Non | Auto-nettoyée si importée |
| Civilité | Non | M. / Mme |
| Source d'acquisition | Non | Facebook, LinkedIn, Bouche à oreille… |
| Centres d'intérêt | Non | Musculation, Cardio, Perte de poids… |

> **Normalisation automatique :**
> - Le numéro de téléphone est automatiquement normalisé (ex. `+212675441705` → `0675441705`)
> - Le CIN est mis en majuscules et les caractères spéciaux sont supprimés
> - La ville est reformatée si elle était au format import (`unique_-_californie` → `Californie`)

> **Contraintes d'unicité :** Le CIN et le numéro de téléphone doivent être uniques dans toute la base.

### 3.2 Consulter l'historique d'un membre

Depuis la fiche client, vous avez accès aux boutons intelligents :
- **Visites** : historique des entrées/sorties au club
- **Abonnements** : liste des commandes/abonnements liés
- **Factures** : factures émises

### 3.3 Marquer une entrée / sortie manuellement

1. Ouvrir la fiche du client
2. Cliquer **"Marquer l'entrée"** → sélectionner le club → confirmer
3. Pour la sortie : cliquer **"Marquer la sortie"** → le système retrouve l'entrée en cours et l'associe

---

## 4. Gestion des Abonnements

Un abonnement est une **Commande de vente** configurée comme abonnement récurrent dans Odoo.

### 4.1 Créer un abonnement

**Menu :** Ventes → Commandes → Nouveau

#### Étape 1 — Sélectionner le client
Saisir le nom ou le numéro dans le champ **Client**. Si le client n'existe pas, le créer à la volée.

#### Étape 2 — Choisir une offre
Le champ **Offre** est le point central. En sélectionnant une offre, les champs suivants sont **remplis automatiquement** :

| Champ auto-rempli | Source |
|---|---|
| Plan récurrent (durée) | Paramétrage de l'offre |
| Date de début | Aujourd'hui (ou lendemain de fin du dernier abonnement actif) |
| Date de fin | Calculée selon la durée du plan |
| Condition de paiement | Paramétrage de l'offre |
| Produit abonnement | Paramétrage de l'offre |
| Club d'accès | Club actuel (si offre locale) |

#### Étape 3 — Vérifier / Ajuster
- **Date de début** : modifiable manuellement (la date de fin recalcule automatiquement)
- **Club d'accès** : pour un abonnement local, sélectionner le bon club
- **Zones d'accès** : dans l'onglet "Abonnement", cocher les zones autorisées (Musculation, Cardio, Piscine…)
- **Assurance** : vérifier qu'une ligne produit assurance est présente — **obligatoire** pour confirmer

#### Étape 4 — Abonnement Duo / Famille
Si l'offre inclut des membres famille, dans l'onglet **"Abonnement"** → section **"Membres famille"** :
1. Cliquer **"Ajouter une ligne"**
2. Renseigner : Nom, Prénom, Téléphone, Email, Date de naissance, CIN
3. Cliquer **"Créer contact"** pour générer la fiche client du membre
4. Maximum **4 membres** par abonnement famille

Après confirmation : cliquer **"Générer cartes famille"** pour créer les contacts et codes RFID.

#### Étape 5 — Confirmer l'abonnement
Cliquer **"Confirmer"**. Odoo vérifie :
- ✅ Un produit assurance est présent
- ✅ Une session de caisse est ouverte (pour les caissiers)

Si une condition manque, un message d'erreur explicite s'affiche.

### 4.2 États d'un abonnement

| État | Signification |
|---|---|
| **Brouillon** | Devis en cours de création |
| **Devis envoyé** | Envoyé au client, en attente |
| **Commande confirmée** | Abonnement actif dans Odoo |
| **En cours** (3_progress) | Abonnement actif métier : paiement atteint + dates valides |
| **En pause** (4_paused) | Paiement insuffisant ou échéance en retard |
| **Clôturé** | Abonnement terminé |

### 4.3 Activation automatique

L'abonnement passe en **"En cours"** automatiquement lorsque :
1. Le **seuil de paiement** est atteint (ex. : 1er versement sur 4 = 25% du total)
2. La **date de début** est atteinte

Il passe en **"Pause"** si :
- Une échéance est dépassée (vérification quotidienne automatique par cron)
- Le paiement est régularisé → repasse en "En cours" automatiquement

### 4.4 Abonnement local vs Multiclub

| Type | Accès |
|---|---|
| **Local** | Un seul club (défini dans "Club d'accès") |
| **Multiclub** | Tous les clubs du réseau |

Ce paramètre vient du **produit** associé à l'offre (champ "Type d'accès club").

---

## 5. Signature du Contrat d'Adhésion

### 5.1 Processus de signature

Le contrat doit être signé **avant la confirmation / premier paiement**.

1. Ouvrir la commande en état **Brouillon** ou **Devis envoyé**
2. Cliquer le bouton **"✍️ Signer le contrat"**
3. Un écran de signature s'ouvre — remettre la **tablette ou le téléphone** au client
4. Le client vérifie le résumé (offre, prix, dates, mode de paiement)
5. Le client saisit son **nom complet** dans le champ "Signé par"
6. Le client **signe dans la zone de signature** avec son doigt ou un stylet
7. Cliquer **"✅ Confirmer la signature"** ou **"🖨️ Signer et Imprimer"**

> **Ce qui se passe automatiquement :**
> - La signature est sauvegardée dans la commande (champ natif Odoo `signature`)
> - Le PDF du contrat est généré et attaché à la commande
> - Le contrat est posté dans le chatter de la commande
> - Un email avec le contrat est envoyé au client (si email renseigné)

### 5.2 Après signature

- Le bouton **"✍️ Signer"** disparaît et est remplacé par **"🖨️ Imprimer le contrat"**
- Les champs **"Signé par"** et **"Signé le"** sont affichés sur la commande
- Le contrat peut être réimprimé à tout moment via le bouton ou le menu **Imprimer → Contrat d'Adhésion**

### 5.3 Contenu du contrat PDF

Le contrat généré contient (2 pages) :

**Page 1 — Contrat :**
- Informations du club (société, adresse, RC)
- Informations du membre (nom, prénom, CIN, adresse, téléphone)
- Modalités d'abonnement (durée, prix, dates, type, horaires, assurance)
- Options souscrites
- Total à payer
- Mode de paiement
- Signature électronique avec nom et date

**Page 2 — Conditions générales :**
- Objet du contrat
- Carte d'abonnement & QR Code
- Conditions d'accès
- Modalités de transfert / résiliation
- Règlement intérieur
- Attestation médicale
- Assurances
- Résiliation à l'initiative du club
- Signature et réception

### 5.4 Effacer et recommencer la signature

Dans la zone de signature, cliquer **"Effacer"** pour remettre à zéro le canvas et recommencer.

---

## 6. Facturation & Paiement

### 6.1 Créer une facture depuis l'abonnement

**Menu :** Depuis la commande confirmée → Bouton **"Créer des factures"**

Odoo génère automatiquement la facture selon la condition de paiement (1 fois, 4 fois, etc.).

### 6.2 Enregistrer un paiement

1. Ouvrir la facture (état "Posté")
2. Cliquer **"Enregistrer un paiement"**
3. Renseigner :
   - **Montant** : pré-rempli avec le montant dû
   - **Mode de paiement** : espèces, carte bancaire, chèque, virement
   - **Session de caisse** : sélectionner la session ouverte (remplie automatiquement pour les caissiers)
   - **Date** : aujourd'hui par défaut
4. Cliquer **"Payer"**

> **Envoi automatique après paiement :**
> Dès validation du paiement, le système envoie automatiquement par email au client :
> - 📄 **Le contrat d'adhésion signé** (si signature présente)
> - 🧾 **Le reçu de paiement**

### 6.3 Suivi des échéances

Pour les paiements en plusieurs fois, sur la facture vous voyez :
- **Prochaine échéance** : date et montant de la prochaine mensualité
- **Échéances payées** : nombre de versements effectués / total
- **En retard** : indicateur visuel si une échéance est dépassée

### 6.4 Paiement en 4 fois — exemple

| Versement | Date | Montant | Action |
|---|---|---|---|
| 1er | Jour J | 25% du total | Paiement → Active l'abonnement |
| 2e | Mois M+1 | 25% du total | Email reçu automatique |
| 3e | Mois M+2 | 25% du total | Email reçu automatique |
| 4e | Mois M+3 | 25% du total | Email reçu automatique |

Si un versement n'est pas payé à la date prévue, l'abonnement passe automatiquement en **pause** le lendemain (cron quotidien). Il se réactive dès régularisation.

---

## 7. Caisse (Gestion de caisse)

### 7.1 Concepts

| Terme | Définition |
|---|---|
| **Caisse** | Un registre physique (ex : "Caisse Club Casablanca") |
| **Session** | Une période d'ouverture : du moment où on ouvre jusqu'à la clôture |
| **Mouvement** | Toute entrée ou sortie d'argent dans la session |

### 7.2 Ouvrir une session

**Menu :** Caisse → Sessions → Nouvelle session

1. Sélectionner la **Caisse** (une seule par club)
2. Saisir le **Fond de caisse** (montant d'ouverture en espèces)
3. Cliquer **"Ouvrir"**

> ⚠️ Il ne peut y avoir **qu'une seule session ouverte** par caisse à la fois.
> Un caissier ne peut pas confirmer une vente sans session ouverte.

### 7.3 Effectuer un versement (dépôt)

1. Dans la session ouverte → cliquer **"Versement"**
2. Saisir le montant et la raison (ex. : "Recette du matin")
3. Confirmer

### 7.4 Effectuer un retrait

1. Dans la session ouverte → cliquer **"Retrait"**
2. Saisir le montant et la raison (ex. : "Achat fournitures")
3. Confirmer

### 7.5 Voir les paiements encaissés

Depuis la session ouverte, le tableau de bord affiche :
- Mouvements par mode de paiement (espèces, carte, chèque, virement)
- Total attendu vs fond initial
- Liste détaillée de tous les mouvements

### 7.6 Fermer une session (Caissier)

1. Dans la session ouverte → cliquer **"Fermer la session"**
2. Saisir le **montant compté** en caisse
3. Le système calcule automatiquement la **différence** (écart)
4. Si écart : saisir une raison
5. Confirmer la fermeture

> Après fermeture, la session est en état **"Fermé"**. Elle n'est pas encore validée par le siège.

### 7.7 Valider une session (Superviseur Caisse)

Après vérification par le superviseur :
1. Ouvrir la session en état "Fermé"
2. Vérifier les montants et les mouvements
3. Cliquer **"Valider"** → la session passe en état **"Validé"**

> Une session validée est **définitive** — elle ne peut plus être modifiée.

### 7.8 Récapitulatif de session (Rapport PDF)

**Menu :** Caisse → Sessions → Sélectionner une session → **Imprimer → Récapitulatif session**

Le rapport contient :
- Informations de session (caissier, dates, état)
- Résumé des montants (ouverture, attendu, compté, différence)
- Détail par mode de paiement
- Journal complet des mouvements

### 7.9 Résumé par mode de paiement

La section **"Récapitulatif par journal"** dans la session liste :

| Mode | Entrées | Sorties | Net |
|---|---|---|---|
| Espèces | xxx MAD | xxx MAD | xxx MAD |
| Carte bancaire | xxx MAD | 0 MAD | xxx MAD |
| Chèque | xxx MAD | 0 MAD | xxx MAD |
| Virement | xxx MAD | 0 MAD | xxx MAD |

---

## 8. CRM & Prospection

### 8.1 Créer un prospect

**Menu :** CRM → Prospects → Nouveau

| Champ | Obligatoire | Note |
|---|---|---|
| Centres d'intérêt | **Oui** | Au moins 1 intérêt sportif |
| Téléphone | **Oui** | Format marocain |
| Nom / Prénom | Non | |
| CIN | Non | |
| Date de naissance | Non | |
| Civilité | Non | |
| Ville | Non | |
| Source d'acquisition | Non | Recommandé pour les statistiques |

### 8.2 Enregistrer une action commerciale

Depuis la fiche du prospect :
1. Cliquer **"Enregistrer une visite commerciale"** (bouton dans le formulaire)
2. Renseigner :
   - **Commercial** : l'agent qui a agi
   - **Type d'action** : Visite / Appel / Email / SMS / Rendez-vous
   - **Notes** : compte-rendu
   - **État** : Brouillon / Réalisé / Annulé
   - **Date prochain contact** : pour planifier le suivi
3. Valider

L'historique complet des contacts est visible dans l'onglet **"Historique de prospection"** sur la fiche du prospect.

### 8.3 Convertir un prospect en opportunité

1. Depuis la fiche du prospect → cliquer **"Convertir en opportunité"** (bouton natif Odoo)
2. Lier à un client existant ou en créer un nouveau
3. Les champs (CIN, téléphone, date de naissance, civilité, centres d'intérêt, source) sont **transférés automatiquement** vers le client

### 8.4 Marquer une opportunité comme "Gagnée"

> ⚠️ **Important :** Odoo bloque le statut "Gagné" si aucune commande confirmée (abonnement) n'est associée à ce client.

Workflow correct :
1. Créer l'abonnement sur le client
2. Confirmer la commande
3. Revenir sur l'opportunité CRM
4. Cliquer **"Marquer comme Gagné"** → l'action est autorisée

---

## 9. Contrôle des Accès / Visites

### 9.1 Enregistrer une entrée

**Option A — Depuis la fiche client :**
1. Ouvrir la fiche du membre
2. Cliquer **"Marquer l'entrée"**
3. Sélectionner le club
4. Confirmer

**Option B — Menu dédié :**
**Menu :** Accès → Entrées → Nouveau

> ⚠️ Le système bloque l'entrée si le membre a déjà une entrée en cours (non clôturée).

### 9.2 Enregistrer une sortie

1. Ouvrir la fiche du membre
2. Cliquer **"Marquer la sortie"**
3. Sélectionner le club
4. Le système retrouve automatiquement l'entrée en cours et l'associe
5. Confirmer

### 9.3 Historique des visites

**Depuis la fiche client** → bouton intelligent **"Visites (N)"**

Le tableau affiche :
- Date et heure d'entrée
- Date et heure de sortie
- Club
- Durée de la visite
- Agent ayant enregistré

---

## 10. Cartes Membres & RFID

### 10.1 Générer un code RFID

Le code RFID est généré automatiquement lors de la création du contact ou de la confirmation de l'abonnement. Il est au format `RFID-XXXXXXXXXX`.

**Pour forcer la génération manuellement :**
Fiche client → Onglet technique ou champ RFID visible selon votre profil.

### 10.2 Imprimer une carte membre

**Menu :** Contacts → Sélectionner un client → **Imprimer → Carte membre**

La carte (format 86mm × 54mm, type carte bancaire) contient :
- Photo du membre
- Nom et prénom
- Plan d'abonnement et dates
- Statut (Actif / En pause / À venir)
- Club d'accès
- Code RFID
- Logo du club (selon la marque : City Club, UFC Gym, Unique…)

> **Prérequis :** Le membre doit avoir une **photo** et un **abonnement actif** pour générer la carte.

### 10.3 Générer les cartes des membres famille

Depuis la commande d'abonnement famille :
1. Renseigner les membres dans l'onglet "Abonnement" → "Membres famille"
2. Cliquer **"Créer contact"** sur chaque ligne pour générer les fiches clients
3. Cliquer **"Générer cartes famille"** pour créer les codes RFID
4. Imprimer chaque carte depuis la fiche du membre

---

## 11. Module Meta Campaign Manager

### 11.1 Vue d'ensemble

Le module **Meta Campaign Manager** permet de :
1. **Importer** les leads générés par les publicités Facebook/Instagram/WhatsApp (fichier CSV Meta Ads)
2. **Assigner** ces leads aux téléconseillers de manière équitable (round-robin)
3. **Suivre** le traitement de chaque lead jusqu'à la conversion

**Menu :** Campagnes Meta → Campagnes

### 11.2 Créer une campagne

1. **Menu :** Campagnes Meta → Campagnes → **Nouveau**
2. Renseigner :
   - **Nom** : ex. "Rentrée Septembre 2025 - Instagram"
   - **Canal** : Facebook / Instagram / WhatsApp / Autre
   - **Date** : date de lancement
   - **Marque** : City Club / UFC Gym / Unique (optionnel)
3. Sauvegarder (état : **Brouillon**)

### 11.3 Importer un fichier CSV Meta

#### Préparer le fichier
Le fichier doit être exporté depuis **Meta Ads Manager** au format CSV avec les colonnes suivantes :

| Colonne CSV | Description |
|---|---|
| `id` | Identifiant unique du lead Meta |
| `created_time` | Date/heure de soumission |
| `ad_id / ad_name` | Identifiant et nom de la publicité |
| `adset_id / adset_name` | Groupe d'annonces |
| `campaign_id / campaign_name` | Campagne Meta |
| `form_id / form_name` | Formulaire Meta |
| `platform` | Facebook, Instagram… |
| `votre_ville` | Ville saisie par le prospect |
| `full_name` | Nom complet |
| `phone_number` | Téléphone |
| `email` | Email (optionnel) |
| `lead_status` | Statut Meta (optionnel) |
| `is_organic` | 1/0 ou true/false |

> Le système détecte automatiquement l'encodage (UTF-8, UTF-16, Latin-1) et le séparateur (virgule ou tabulation).

#### Importer

1. Dans la fiche de la campagne → champ **"Fichier CSV"** → charger le fichier
2. Cliquer **"Importer CSV"**
3. Le système crée les lignes de leads et affiche :
   - Nombre de leads importés
   - Nombre de doublons ignorés (même `id` Meta déjà présent)

> **Doublons :** Si vous importez deux fois le même fichier, les doublons sont automatiquement détectés et ignorés. Seuls les nouveaux leads sont ajoutés.

#### Activer la campagne

Après import → cliquer **"Activer"** → état passe à **"Actif"**

### 11.4 Assigner les leads aux téléconseillers

1. Depuis la campagne → cliquer **"Assigner les leads"**
2. L'assistant d'assignation s'ouvre :
   - **Agents** : sélectionner un ou plusieurs téléconseillers (liste filtrée aux profils "Téléconseiller")
   - **Leads à assigner** : pré-rempli avec tous les leads non assignés — vous pouvez en retirer
3. Cliquer **"Assigner"**

**Distribution automatique (Round-Robin) :**
Les leads sont répartis équitablement entre les agents sélectionnés.
- 10 leads / 3 agents → Agent A : 4, Agent B : 3, Agent C : 3
- L'ordre est déterministe et reproductible

**Ce qui est créé automatiquement :**
- Une **opportunité CRM** par lead (type="Opportunité")
  - Nom du lead, téléphone, email, ville pré-remplis
  - Assignée à l'agent
  - Source UTM : canal Meta (Facebook/Instagram/…) + médium "Publicité Meta"
  - Description : informations complètes de la campagne (nom de la pub, du groupe d'annonces…)
  - ⚠️ Si le numéro de téléphone existe déjà dans la base, un avertissement est ajouté dans la description

### 11.5 Suivi par le téléconseiller

Chaque téléconseiller retrouve ses leads assignés dans son **pipeline CRM** (Menu : CRM).

Pour traiter un lead :
1. Ouvrir l'opportunité
2. Enregistrer les actions : **"Enregistrer une visite commerciale"**
   - Type : Appel / RDV / Visite…
   - Notes de l'échange
   - Statut : Réalisé / Non répondu / Faux numéro…
3. Planifier le prochain contact

### 11.6 Statuts de traitement d'un lead

| Statut | Signification | Déclencheur |
|---|---|---|
| **Nouveau** | Assigné, pas encore contacté | Aucun historique |
| **En cours** | Au moins un contact établi | 1+ historique en brouillon/réalisé |
| **Abouti** | Converti (RDV ou visite effectuée) | Historique avec état "Réalisé" |
| **Non abouti** | Tous les contacts annulés | Tous historiques en état "Annulé" |

### 11.7 Tableau de bord de la campagne

La vue Kanban / formulaire de la campagne affiche en temps réel :

| Métrique | Description |
|---|---|
| **Total leads** | Nombre total de lignes importées |
| **Non assignés** | Leads en attente d'assignation |
| **Assignés** | Leads transmis aux téléconseillers |
| **Aboutis** | Leads avec au moins 1 action réalisée |
| **Non aboutis** | Leads abandonnés |
| **En cours** | Leads en traitement actif |
| **Appels** | Nombre d'actions "Appel" |
| **Visites** | Nombre d'actions "Visite" |
| **RDV** | Nombre d'actions "Rendez-vous" |
| **Convertis** | Opportunités marquées "Gagnées" |
| **Perdus** | Opportunités marquées "Perdues" |

### 11.8 Annuler des assignations (Admin uniquement)

Si des leads ont été mal assignés :
1. Depuis la campagne → **"Annuler les assignations"**
2. Le système vérifie chaque lead :
   - Si l'agent n'a **aucun historique** → assignation annulée, lead remis en "Non assigné"
   - Si l'agent a **déjà commencé le traitement** → blocage avec message d'erreur listant les leads concernés

> Cette action est réservée aux **Administrateurs opérationnels** uniquement.

### 11.9 Clôturer une campagne

Quand tous les leads sont traités → cliquer **"Clôturer"**
- État passe à **"Clôturé"**
- La campagne reste consultable mais n'accepte plus de nouveaux imports

---

## 12. Rapports disponibles

### 12.1 Contrat d'adhésion

**Accès :** Commande → Imprimer → **Contrat d'Adhésion**

Contient : informations club + membre, modalités d'abonnement, signature électronique, conditions générales (2 pages).

### 12.2 Reçu de paiement

**Accès :** Paiement → Imprimer → **Reçu de paiement**

Reçu officiel du paiement avec : référence, montant, date, mode de paiement, client.

### 12.3 Carte membre

**Accès :** Contact → Imprimer → **Carte membre**

Carte format crédit (86×54mm) avec photo, nom, abonnement, RFID, logo du club.

### 12.4 Récapitulatif de session de caisse

**Accès :** Caisse → Session → Imprimer → **Récapitulatif session**

Rapport PDF de clôture avec tous les mouvements et totaux par mode de paiement.

---

## 13. Configuration & Administration

### 13.1 Créer un club (société)

**Menu :** Paramètres → Sociétés → Nouvelle société

Champs spécifiques Nation Sportive :
- **Abréviation** : code court du club (ex. "NS-RBT")
- **Type de club** : Premium / Indéfini
- **Marque** : City Club / UFC Gym / Unique (pour les sociétés mères)
- **Facturation via société mère** : cocher si les factures doivent être émises par la société mère

> **Création automatique :** Lors de la création d'une société, une caisse par défaut est automatiquement créée.

### 13.2 Créer une offre d'abonnement

**Menu :** Configuration → Offres d'abonnement → Nouveau

| Champ | Description |
|---|---|
| Nom | ex. "Local Standard 12 mois" |
| Produit | Produit récurrent (doit avoir "Récurrent" activé) |
| Plan récurrent | 1 mois / 3 mois / 6 mois / 12 mois / 24 mois |
| Condition de paiement | 1 fois / 4 fois / … |

Le produit associé détermine automatiquement :
- Type d'accès (Local / Multiclub)
- Horaires limités ou non
- Produit assurance associé

### 13.3 Créer des zones d'accès

**Menu :** Configuration → Zones d'accès → Nouvelle zone

Champs :
- **Nom** : MUSCULATION, CARDIO, PISCINE, HAMMAM, COURS COLLECTIFS…
- **Société** : club auquel appartient la zone
- **Code** : identifiant court

### 13.4 Sources d'acquisition

**Menu :** Configuration → Sources d'acquisition

Sources disponibles par défaut :
Facebook, LinkedIn, Google Search, Google Display, Radio, Bouche à oreille, Conventions, Flyers, SMS, TV, Presse, Avito, RTB

### 13.5 Centres d'intérêt sportifs

**Menu :** Configuration → Centres d'intérêt

Exemples : Musculation, Fitness, Cardio Training, Perte de poids, Prise de masse, Cross Training

### 13.6 Gestion des utilisateurs

**Menu :** Paramètres → Utilisateurs → Nouveau

À la création d'un utilisateur assigné à une société, une caisse lui est automatiquement liée si sa société en possède une.

> **Recommandation :** Assigner chaque caissier à **un seul club** pour éviter les conflits de session.

---

## 14. FAQ & Résolution de problèmes

### Q1 : Le bouton "Confirmer" est bloqué avec un message sur la caisse

**Cause :** Le caissier n'a pas de session de caisse ouverte.

**Solution :**
1. Aller dans Caisse → Sessions
2. Vérifier qu'une session est bien ouverte pour le club
3. Si non : ouvrir une nouvelle session
4. Retourner sur la commande et confirmer

---

### Q2 : Le bouton "Confirmer" demande un produit assurance

**Cause :** L'abonnement contient un produit récurrent mais aucune ligne assurance.

**Solution :**
1. Dans les lignes de commande, ajouter le produit assurance correspondant à l'offre
2. Re-confirmer

---

### Q3 : L'abonnement passe en "Pause" automatiquement

**Cause :** Une échéance de paiement est dépassée.

**Solution :**
1. Aller sur la facture concernée
2. Enregistrer le paiement de l'échéance en retard
3. L'abonnement repassera en "En cours" automatiquement le lendemain (cron nocturne) ou immédiatement si le cron est lancé

---

### Q4 : Le client n'a pas reçu son email avec le contrat

**Causes possibles :**
- Le champ Email du client est vide
- Le serveur SMTP n'est pas configuré

**Solution :**
1. Vérifier l'email du client dans sa fiche contact
2. Vérifier la configuration SMTP dans Paramètres → Courrier électronique → Serveurs sortants
3. Le contrat peut toujours être envoyé manuellement depuis le chatter de la commande

---

### Q5 : Le PDF du contrat affiche des caractères illisibles (Ã©, Ã¨…)

**Cause :** Problème d'encodage UTF-8 avec wkhtmltopdf.

**Solution :** Ce problème est corrigé automatiquement par le module via un override de la commande wkhtmltopdf (`--encoding utf-8`). Si le problème persiste, contacter l'administrateur système pour vérifier la version de wkhtmltopdf.

---

### Q6 : Le lead Meta ne peut pas être désassigné

**Cause :** Le téléconseiller a déjà enregistré au moins une action (historique de prospection).

**Solution :**
- Si le traitement est erroné, demander au téléconseiller de supprimer ses historiques
- Ou procéder à la réassignation manuellement en modifiant directement l'opportunité CRM

---

### Q7 : Je ne vois pas le bouton "Signer le contrat"

**Causes possibles :**
- La commande est déjà confirmée (état "Commande") — le bouton n'est visible qu'en Brouillon/Devis
- Le contrat est déjà signé — le bouton "Signer" est remplacé par "Imprimer le contrat"

---

### Q8 : Le CIN ou le téléphone est refusé à la saisie

**Cause :** Un autre client possède déjà ce CIN ou ce numéro.

**Solution :**
1. Rechercher le client existant avec ce CIN/téléphone
2. Fusionner les fiches si c'est le même client
3. Ou vérifier s'il s'agit d'une saisie erronée

---

### Q9 : La carte membre ne s'imprime pas

**Causes possibles :**
- Le membre n'a pas de photo → ajouter une photo à la fiche client
- Le membre n'a pas d'abonnement actif → vérifier le statut de l'abonnement

---

*Documentation générée par KJR TELECOM — Nation Sportive v19.0.1*
*Pour toute question technique : support@kjr-telecom.com*

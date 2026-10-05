# Configurateur d'abonnements (Odoo 19)

Module **à part** pour la configuration des abonnements en vente : marques (City Club, Unique Fitness, UFC Gym), types d’offre, durées, variantes, grille de prix, options, packs, plan de paiement (1/3/4 fois, dates libres), abonnement famille (payeur / rattachés).

## Dépendances

- `sale_management`
- `nation_sportive`

## Installation

1. Copier le dossier `subscription_configurator` dans le répertoire des addons (ex. `custom/addons/`).
2. Mettre à jour la liste des applications.
3. Installer le module **Configurateur d'abonnements**.

## Utilisation

### Catalogue (Configuration)

- **Vente > Configuration > Configurateur abonnements** :
  - **Marques** : City Club, Unique Fitness, UFC Gym (données de démo fournies).
  - **Types d’offre** : Local, Multiclub, UFC Card, etc.
  - **Durées** : 1 semaine, 1 mois, 3 mois, 12 mois, 24 mois.
  - **Variantes** : Standard, Séance d’essai, Famille (4 pers.), Kids 3/6/12/24 mois.
  - **Grille de prix** : une ligne par combinaison Marque × Type × Durée × Variante.
  - **Options** : carnets coaching, assurances, réédition carte, transfert (prix par défaut ou par marque).
  - **Packs** : packs prédéfinis avec prix fixe (optionnel produit lié).

### Sur une commande (Devis / Commande)

1. **Configurer l’abonnement** (bouton en en-tête) : ouvrir le wizard, choisir Marque → Type → Durée → Variante (et éventuellement un pack). Le prix est calculé depuis la grille (ou le pack). Option « Ajouter en ligne de commande » : crée une ligne avec ce prix (produit « Abonnement » par défaut, ou produit du pack).
2. **Plan de paiement** (bouton en en-tête) : choisir 1, 3 ou 4 fois, puis saisir les **dates d’échéance libres** et les montants par échéance.
3. **Famille** : sur la commande, champs **Abonnement payeur** et **Abonnements rattachés** pour lier un abonnement payeur (maître) et des rattachés (suspension des rattachés si le payeur est en défaut — à brancher sur votre processus de relance / contrôle d’accès).

### Produit par défaut pour les lignes abonnement

Le configurateur cherche un **produit** dont le nom contient « abonnement » (vente activée). En l’absence de tel produit, créer un produit de type **Service** nommé par ex. « Abonnement » et activé à la vente.

## Données de démo

Le fichier `data/subscription_configurator_data.xml` charge (noupdate=1) :

- Les 3 marques, types d’offre (dont UFC Card, Unique Card, Champion Card), durées, variantes.
- Des lignes de grille de prix pour City Club, Unique Fitness et UFC Gym (exemples du catalogue fourni).
- Quelques options (coaching 10/20 séances, assurance City Club, réédition carte, transfert).

Vous pouvez compléter la grille et les options depuis **Configuration > Configurateur abonnements**.

## Récapitulatif des choix

- **Qui configure** : Vente.
- **Produits** : peu de produits + variantes + **grille de prix** (option B).
- **Packs** : produits pack prédéfinis, une ligne = un prix pack.
- **Options** : produits séparés + grille de prix par marque si besoin.
- **Paiement** : 1 fois ou 3/4 fois avec **dates libres**.
- **Famille** : abonnement **Payeur** + abonnements **Rattachés** (option B).

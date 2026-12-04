# Messages du site — mise en service (une seule fois, ~10 minutes)

Les messages envoyés depuis « Nous écrire » sont gardés dans une base Supabase
appartenant à la chaîne. Tant qu'elle n'est pas branchée, le formulaire affiche
« bientôt disponible ».

## 1. Créer le projet (gratuit)
1. Créer un compte sur https://supabase.com avec l'adresse de la chaîne.
2. *New project* → nom : `kalonjitv` → région : *East US* → noter le mot de passe de la base.

## 2. Créer la table
*SQL Editor* → coller le contenu de `supabase/schema.sql` → *Run*.

## 3. Déployer les deux fonctions
Avec la ligne de commande Supabase (ou demander à Claude, avec l'accès au projet) :
```
supabase login
supabase link --project-ref <ID_DU_PROJET>
supabase functions deploy contact --no-verify-jwt
supabase functions deploy messages-admin --no-verify-jwt
supabase secrets set GITHUB_REPO=Dmulunda/kalonjitv IP_SALT=<texte-au-hasard>
```
Si le dépôt GitHub est transféré au compte de la chaîne, mettre à jour `GITHUB_REPO`.
Si le site utilise un autre domaine, ajouter `ALLOWED_ORIGINS=https://domaine1,https://domaine2`.

## 4. Brancher le site
Espace admin → onglet **Messages** → coller l'adresse
`https://<ID_DU_PROJET>.supabase.co/functions/v1` → *Enregistrer*.

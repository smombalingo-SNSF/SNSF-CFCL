# Procédures

## 1. Mettre en ligne une modification

1. Ouvrez https://github.com/smombalingo-snsf/SNSF-CFCL/upload/main (pour un fichier de `data`, ajoutez `/data` à la fin de l'adresse).
2. Glissez le fichier dans la page.
3. Cliquez sur **Commit changes**.
4. Attendez 2 à 3 minutes, ouvrez le site et appuyez sur **Ctrl + F5**.

## 2. Revenir à une version précédente du site

1. Ouvrez https://github.com/smombalingo-snsf/SNSF-CFCL/commits/main/index.html. La liste montre toutes les versions, avec leur date.
2. Sur la ligne de la dernière version correcte, cliquez sur l'icône **View code at this point** (« < > » ou une page).
3. Cliquez sur l'icône de téléchargement (**Download raw file**).
4. Vérifiez que le fichier s'appelle bien `index.html`, puis mettez-le en ligne avec la procédure 1.

La même méthode vaut pour un fichier de données : remplacez `index.html` par `data/nom_du_fichier` dans l'adresse.

## 3. Faire une sauvegarde complète

1. Ouvrez https://github.com/smombalingo-snsf/SNSF-CFCL.
2. Cliquez sur **Code**, puis **Download ZIP**.
3. Conservez ce fichier hors de GitHub, par exemple une fois par mois et avant chaque modification importante.

## 4. Vérifier la mise à jour automatique

1. Ouvrez https://github.com/smombalingo-snsf/SNSF-CFCL/actions.
2. La dernière ligne doit porter une coche verte. Une croix rouge signale un échec : le site garde alors les dernières données valides.
3. Pour relancer la mise à jour : **Déployer le site SNSF-CFCL**, puis **Run workflow**.

## 5. Mettre à jour les résultats forestiers

1. Téléchargez la table des polygones (page Rapports du site) et importez-la dans Google Earth Engine.
2. Relancez le calcul et exportez les trois fichiers CSV.
3. Vérifiez que les noms et les colonnes sont identiques à ceux des fichiers existants : `cfcl_hansen.csv`, `cfcl_hansen_seuil10.csv`, `cfcl_hansen_seuil50.csv`.
4. Mettez-les en ligne dans `data`.
5. Ouvrez la page Administration, absente du menu : https://smombalingo-snsf.github.io/SNSF-CFCL/#admin. Le diagnostic ne doit signaler ni « Calcul non effectué » nouveau, ni « Nom incohérent ».

## 6. Renseigner le responsable du site

Dans `data/config.json`, ajoutez les lignes suivantes avec vos informations, sans supprimer la ligne `gee_app` :

```json
{
  "gee_app": "(garder l'adresse existante)",
  "organisme": "",
  "responsable": "",
  "contact": "",
  "licence": ""
}
```

## 7. Feux actifs (NASA FIRMS)

La mise à jour de chaque nuit lit les feux des 30 derniers jours avec la clé enregistrée dans le secret `FIRMS_MAP_KEY`.

1. Pour vérifier : ouvrez https://github.com/smombalingo-snsf/SNSF-CFCL/actions, puis la dernière exécution, puis **deploy**, puis l'étape **Mettre à jour les feux actifs (FIRMS)**. La dernière ligne donne le nombre de détections.
2. Pour changer la clé : **Settings**, **Secrets and variables**, **Actions**, puis le crayon à côté de `FIRMS_MAP_KEY`.
3. Si la clé est refusée ou si FIRMS ne répond pas, le site garde les derniers feux publiés. Les dates affichées dans la légende indiquent leur âge.

## 8. Nombre d'alertes (Global Forest Watch)

La mise à jour de chaque nuit compte les alertes GLAD et RADD dans chaque CFCL avec la clé enregistrée dans le secret `GFW_API_KEY`.

1. Pour obtenir une clé (valable un an) :
   - Ouvrez https://data-api.globalforestwatch.org/docs, puis `POST /auth/sign-up`, **Try it out**. Remplissez `name` et `email`, cliquez sur **Execute**, puis suivez le message reçu pour choisir un mot de passe.
   - Sous Windows, ouvrez PowerShell et collez les lignes ci-dessous. Une fenêtre demande l'adresse électronique et le mot de passe du compte. La réponse donne la clé (`api_key`) et sa date d'expiration (`expires_on`).

```powershell
$A = "https://data-api.globalforestwatch.org"
$c = Get-Credential
$t = (Invoke-RestMethod -Method Post "$A/auth/token" -Body @{username=$c.UserName; password=$c.GetNetworkCredential().Password}).data.access_token
$k = @{alias="snsf-cfcl"; organization="SNSF-CFCL"; email=$c.UserName; domains=@("smombalingo-snsf.github.io")} | ConvertTo-Json
(Invoke-RestMethod -Method Post "$A/auth/apikey" -Headers @{Authorization="Bearer $t"} -ContentType "application/json" -Body $k).data
```

2. Pour enregistrer ou changer la clé : **Settings**, **Secrets and variables**, **Actions**, puis **New repository secret** (nom : `GFW_API_KEY`) ou le crayon à côté du nom.
3. La clé a une date d'expiration, `expires_on` : notez-la et créez une nouvelle clé avant.
4. Pour vérifier : https://github.com/smombalingo-snsf/SNSF-CFCL/actions, dernière exécution, **deploy**, étape **Mettre à jour le nombre d'alertes (GFW)**. La dernière ligne donne le nombre de CFCL dénombrées.
5. Si la clé est refusée ou si le service ne répond pas, le site garde les derniers nombres publiés. La date affichée dans la page Surveillance indique leur âge.

## 9. Règles de sécurité

- N'écrivez jamais de mot de passe ni de clé d'accès dans un fichier du dépôt : il est public.
- N'ajoutez que des données dont la publication est autorisée par les communautés et par la source.
- Activez la double authentification sur le compte GitHub.

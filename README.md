# AZAÉ INTELLIGENCE

**Anticiper, comprendre et mieux décider.** Site de veille publique destiné au suivi des services à la personne dans les 101 départements français, métropole et outre-mer.

## Site

Le site est une application statique HTML/CSS/JavaScript sans dépendance de serveur. Les pages réglementaire, économique, concurrentielle, technologique, PESTEL, journal des sources, notes de veille, axes de surveillance, analyse personnelle et À propos sont regroupées dans `index.html`. Recherche, filtres par département, dates et score, export CSV et impression (enregistrer en PDF depuis le navigateur) sont inclus. Le répertoire des départements est dans `data/departments.json`. Les axes et notes personnelles restent dans le stockage local du navigateur ; ne saisissez pas de données confidentielles.

### Activer GitHub Pages

Dans **Settings → Pages → Build and deployment**, choisissez **Deploy from a branch**, puis `main` et `/(root)`, et enregistrez. Le dépôt contient `index.html` à la racine : GitHub Pages le sert directement, sans action de build ni permission Pages pour un workflow. Après avoir enregistré la source, un nouveau push sur `main` déclenche le déploiement; les mises à jour des fichiers de données par les workflows RSS seront aussi publiées avec la branche. Adresse prévue : `https://ybayezzou-stack.github.io/veille-strategique/`. Aucun contenu initial n’est simulé.

## Collectes automatiques

Le workflow `.github/workflows/collectes-veille.yml` orchestre les catégories en UTC pour éviter les conflits d’écriture :

| Veille | Fréquence | Horaire |
|---|---|---|
| Réglementaire | Quotidienne | 06:15 |
| Économique, concurrentielle, technologique | Lundi | 06:15, après la collecte réglementaire |
| Synthèse factuelle | Lundi | À la fin des collectes |

Chaque collecte interroge un flux de recherche **Google Actualités RSS** avec les thèmes configurés dans `scripts/collect.py`, conserve les métadonnées, déduplique les liens, met à jour les éléments modifiés et journalise les erreurs. Les catégories sont lancées l’une après l’autre dans un seul workflow. Le lancement manuel depuis **Actions** permet de choisir une catégorie ou toutes. Les flux sont un agrégateur, pas une preuve de consultation de la publication intégrale ; vérifiez toujours le lien d’origine avant usage.

La synthèse reprend les éléments collectés au cours des sept derniers jours, classe par veille, cite les liens des flux et indique explicitement les catégories sans nouveauté. Elle ne produit ni analyse stratégique ni préconisation. Les requêtes Google peuvent retourner zéro résultat ou échouer ; l’état réel figure dans `data/status.json`.

## Fiabilité, sources et limites

Le score sur 10 additionne cinq critères de 0 à 2 : auteur, date, sources d’origine, cohérence des métadonnées et intention/nature de l’émetteur. Chaque note est accompagnée d’une justification produite à partir des champs effectivement reçus. L’absence d’auteur, date ou éditeur n’est pas remplacée par une supposition. Les scores modestes et l’avertissement « métadonnées RSS uniquement » sont intentionnels : ils ne garantissent pas la véracité. Les conséquences pratiques et dates d’entrée en vigueur restent « non établies » tant que le flux ne fournit pas de preuve vérifiable.

Le répertoire `data/sources.json` contient des liens de référence à consulter manuellement. Il ne prétend pas que ces organismes sont interrogés par les workflows. Actuellement, seule l’indexation publique de Google Actualités RSS est collectée. Les plateformes sociales, publications LinkedIn privées ou protégées, sites derrière authentification et API payantes ne sont pas collectés. Aucun contournement d’accès n’est tenté. Les flux consultés, dates et erreurs se trouvent dans `data/status.json`.

Aucune clé API, aucun abonnement et aucun service IA ne sont requis. Poppins et Inter sont utilisées si elles sont déjà installées ; aucun service de polices tiers n’est appelé. L’export PDF utilise l’impression du navigateur. Les workflows de collecte nécessitent l’autorisation d’écriture des Actions pour mettre à jour le journal : **Settings → Actions → General → Workflow permissions → Read and write permissions**.

## Développement local

Servir le dépôt par un serveur HTTP statique (les navigateurs bloquent souvent `fetch()` des fichiers JSON sur `file://`) :

```sh
python -m http.server 8000
```

Puis ouvrir `http://localhost:8000`. Les collectes peuvent être testées avec `python scripts/collect.py --category reglementaire` et la synthèse avec `python scripts/summarize.py`. La collecte nécessite un accès réseau sortant à Google Actualités RSS.

## Confidentialité et droits

Le dépôt et les données générées sont publics. N’y placez aucune donnée personnelle, confidentielle, opérationnelle ou appartenant à Azaé. Les articles et marques cités restent la propriété de leurs éditeurs. Les notes des axes/analyse sont conservées seulement dans le navigateur de l’utilisateur.

© 2026 – Azaé Intelligence | Conçu et créé par Yousra Bayezzou

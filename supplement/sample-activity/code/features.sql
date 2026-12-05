WITH candidate_events AS (
  SELECT CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id, actor.login AS actor_login,
         repo.id AS repo_id, repo.name AS repo_name, type AS event_type,

        CAST(NULL AS STRING) AS action,
        CAST(NULL AS STRING) AS actor_type

  FROM `githubarchive.day.2024*`
  WHERE _TABLE_SUFFIX BETWEEN '0101' AND '0904'
    AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent')
),
by_login AS (SELECT * FROM `PROJECT.DATASET.public_roster` WHERE actor_id IS NULL),
by_id AS (SELECT * FROM `PROJECT.DATASET.public_roster` WHERE actor_id IS NOT NULL),
matched AS (
  SELECT COALESCE(id_match.country, login_match.country) AS country,
         COALESCE(id_match.login, login_match.login) AS login,
         CAST(historical_id AS STRING) AS actor_id,
         COALESCE(CAST(historical_id AS STRING), LOWER(actor_login)) AS candidate_key,
         actor_login,
         DATE(created_at, 'UTC') AS date_utc,
         TIMESTAMP_TRUNC(created_at,HOUR,'UTC') AS hour_utc,
         created_at,
         CAST(repo_id AS STRING) AS repo_id, repo_name,
         event_type, event_id, action, actor_type,
         REGEXP_CONTAINS(LOWER(COALESCE(actor_login, '')), r'\[bot\]$')
           OR REGEXP_CONTAINS(LOWER(COALESCE(id_match.login, login_match.login)), r'\[bot\]$') AS is_explicit_bot

  FROM candidate_events AS e
  LEFT JOIN by_id id_match ON CAST(e.historical_id AS STRING)=id_match.actor_id
  LEFT JOIN by_login login_match ON LOWER(e.actor_login)=login_match.login AND id_match.actor_id IS NULL
  WHERE COALESCE(id_match.country, login_match.country) IS NOT NULL
)

SELECT matched.* FROM matched

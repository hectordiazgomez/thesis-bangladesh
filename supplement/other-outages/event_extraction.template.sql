WITH candidate_events AS (
  SELECT 'IR' AS n4_case, CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id,
         actor.login AS actor_login, repo.id AS repo_id, repo.name AS repo_name, type AS event_type
  FROM `githubarchive.day.2019*`
  WHERE _TABLE_SUFFIX BETWEEN '0502' AND '1214' AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent') UNION ALL
  SELECT 'KZ' AS n4_case, CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id,
         actor.login AS actor_login, repo.id AS repo_id, repo.name AS repo_name, type AS event_type
  FROM `githubarchive.day.2021*`
  WHERE _TABLE_SUFFIX BETWEEN '0621' AND '1231' AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent') UNION ALL
  SELECT 'KZ' AS n4_case, CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id,
         actor.login AS actor_login, repo.id AS repo_id, repo.name AS repo_name, type AS event_type
  FROM `githubarchive.day.2022*`
  WHERE _TABLE_SUFFIX BETWEEN '0101' AND '0202' AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent') UNION ALL
  SELECT 'VE' AS n4_case, CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id,
         actor.login AS actor_login, repo.id AS repo_id, repo.name AS repo_name, type AS event_type
  FROM `githubarchive.day.2018*`
  WHERE _TABLE_SUFFIX BETWEEN '0821' AND '1231' AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent') UNION ALL
  SELECT 'VE' AS n4_case, CAST(id AS STRING) AS event_id, created_at, actor.id AS historical_id,
         actor.login AS actor_login, repo.id AS repo_id, repo.name AS repo_name, type AS event_type
  FROM `githubarchive.day.2019*`
  WHERE _TABLE_SUFFIX BETWEEN '0101' AND '0404' AND type IN ('PushEvent', 'PullRequestEvent', 'PullRequestReviewEvent', 'PullRequestReviewCommentEvent', 'IssuesEvent', 'ReleaseEvent', 'CreateEvent', 'IssueCommentEvent', 'CommitCommentEvent')),
base_roster AS (SELECT * FROM `{{base_roster_table}}`),
n4_only AS (SELECT * FROM `{{treated_roster_table}}`),
matched AS (
 SELECT e.n4_case,
        COALESCE(treated.country,base_ids.country,base_logins.country) AS country,
        COALESCE(treated.login,base_ids.login,base_logins.login) AS login,
        CAST(e.historical_id AS STRING) AS actor_id,
        COALESCE(CAST(e.historical_id AS STRING),LOWER(e.actor_login)) AS candidate_key,
        e.actor_login, DATE(e.created_at,'UTC') AS date_utc,
        TIMESTAMP_TRUNC(e.created_at,HOUR,'UTC') AS hour_utc, e.created_at,
        CAST(e.repo_id AS STRING) AS repo_id, e.repo_name, e.event_type, e.event_id,
        CAST(NULL AS STRING) AS action,
        CAST(NULL AS STRING) AS actor_type,
        ENDS_WITH(LOWER(COALESCE(e.actor_login,'')),'[bot]')
          OR ENDS_WITH(LOWER(COALESCE(treated.login,base_ids.login,base_logins.login,'')),'[bot]') AS is_explicit_bot
 FROM candidate_events e
 LEFT JOIN n4_only treated ON CAST(e.historical_id AS STRING)=treated.actor_id AND e.n4_case=treated.country
 LEFT JOIN base_roster base_ids ON CAST(e.historical_id AS STRING)=base_ids.actor_id AND treated.actor_id IS NULL
 LEFT JOIN base_roster base_logins ON base_logins.actor_id IS NULL AND base_logins.login=LOWER(e.actor_login)
      AND treated.actor_id IS NULL AND base_ids.actor_id IS NULL
 WHERE COALESCE(treated.country,base_ids.country,base_logins.country) IS NOT NULL
)
SELECT * FROM matched

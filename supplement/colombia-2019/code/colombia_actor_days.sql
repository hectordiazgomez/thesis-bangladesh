-- Actor-day observations for Colombia in the Venezuela 2019 calendar.
-- Substitute {{ROSTER_SOURCE}} with SQL selecting one INT64 actor_id and one
-- BOOL is_roster_bot per frozen Colombian profile. Retain other roster fields locally.
WITH roster_input AS (
  {{ROSTER_SOURCE}}
),
roster AS (
  SELECT actor_id, LOGICAL_OR(COALESCE(is_roster_bot, FALSE)) AS is_roster_bot
  FROM roster_input
  WHERE actor_id > 0
  GROUP BY actor_id
),
archive AS (
  SELECT
    DATE(created_at, 'UTC') AS date_utc,
    actor.id AS actor_id,
    type AS event_type,
    IF(DATE(created_at, 'UTC') < DATE '2018-12-19',
       ENDS_WITH(LOWER(COALESCE(actor.login, '')), '[bot]'), FALSE) AS is_archive_bot
  FROM `githubarchive.day.2018*`
  WHERE _TABLE_SUFFIX BETWEEN '0821' AND '1231'
    AND type IN ('CreateEvent', 'IssuesEvent', 'PullRequestEvent',
                 'PullRequestReviewCommentEvent', 'PushEvent', 'ReleaseEvent',
                 'IssueCommentEvent', 'CommitCommentEvent')
  UNION ALL
  SELECT DATE(created_at, 'UTC'), actor.id, type,
         IF(DATE(created_at, 'UTC') < DATE '2018-12-19',
            ENDS_WITH(LOWER(COALESCE(actor.login, '')), '[bot]'), FALSE)
  FROM `githubarchive.day.2019*`
  WHERE _TABLE_SUFFIX BETWEEN '0101' AND '0404'
    AND type IN ('CreateEvent', 'IssuesEvent', 'PullRequestEvent',
                 'PullRequestReviewCommentEvent', 'PushEvent', 'ReleaseEvent',
                 'IssueCommentEvent', 'CommitCommentEvent')
)
SELECT
  'VE' AS n4_case,
  'CO' AS country,
  CAST(actor_id AS STRING) AS actor_id,
  CAST(actor_id AS STRING) AS candidate_key,
  date_utc,
  date_utc < DATE '2018-12-19' AS in_eligibility_period,
  LOGICAL_OR(is_archive_bot) AS is_archive_eligibility_bot,
  LOGICAL_OR(is_roster_bot) AS is_roster_bot,
  COUNTIF(event_type = 'CreateEvent') > 0 AS has_create,
  COUNTIF(event_type = 'IssuesEvent') > 0 AS has_issues,
  COUNTIF(event_type = 'PullRequestEvent') > 0 AS has_pull_request,
  COUNTIF(event_type = 'PullRequestReviewCommentEvent') > 0 AS has_pull_request_review_comment,
  COUNTIF(event_type = 'PushEvent') > 0 AS has_push,
  COUNTIF(event_type = 'ReleaseEvent') > 0 AS has_release,
  COUNTIF(event_type = 'IssueCommentEvent') > 0 AS has_issue_comment,
  COUNTIF(event_type = 'CommitCommentEvent') > 0 AS has_commit_comment
FROM archive
JOIN roster USING (actor_id)
WHERE date_utc BETWEEN DATE '2018-08-21' AND DATE '2019-04-04'
  AND (
    date_utc < DATE '2018-12-19'
    OR event_type NOT IN ('IssueCommentEvent', 'CommitCommentEvent')
  )
GROUP BY actor_id, date_utc

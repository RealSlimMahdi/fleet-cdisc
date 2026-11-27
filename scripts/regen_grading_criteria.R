# Regenerate Fleet's toxicity-grading criteria files from admiral metadata.
#
# Usage (from the repository root, with R and admiral installed):
#   Rscript scripts/regen_grading_criteria.R
#
# Each admiral table atoxgr_criteria_* becomes one JSON file under
# src/fleet/adam/grading/criteria/. GRADE_CRITERIA_CODE (an R case_when) and
# FILTER are parsed with R's own parser and written as expression trees, so the
# JSON holds the same rules as admiral. The admiral text of each term is kept
# under "source" for review. Do not edit the JSON files by hand: a Fleet rule
# that must differ from admiral goes in OVERRIDES below, with its reason.
#
# Expression nodes:
#   leaves  number | true | false | {"var": "AVAL"} | {"str": "M"} | {"param": "high_indicator"}
#   calls   {"op": OP, "args": [...]}; OP is one of
#           and or not is_na in lt le gt ge eq ne mul add sub neg signif
#           age (with "unit": "days" | "months" | "years"; args: start, end)

suppressMessages({
  library(admiral)
  library(jsonlite)
})

OUT_DIR <- file.path("src", "fleet", "adam", "grading", "criteria")
SCHEMA_VERSION <- 2L

FILES <- c(
  ctcae_v4 = "atoxgr_criteria_ctcv4",
  ctcae_v4_uscv = "atoxgr_criteria_ctcv4_uscv",
  ctcae_v5 = "atoxgr_criteria_ctcv5",
  ctcae_v5_uscv = "atoxgr_criteria_ctcv5_uscv",
  ctcae_v6 = "atoxgr_criteria_ctcv6",
  ctcae_v6_uscv = "atoxgr_criteria_ctcv6_uscv",
  daids = "atoxgr_criteria_daids",
  daids_uscv = "atoxgr_criteria_daids_uscv"
)

# Fleet deviations from admiral: list(system = list(TERM = function(entry) entry)).
# Each override must state its reason in a comment, and is a line of ADR-0014.
# An override reads the arms as admiral wrote them, so it checks the arm it
# changes and stops when a new admiral version moves it.

when_node <- function(arm) fromJSON(arm$when, simplifyVector = FALSE)

# BDS-F08. CTCAE v4.03, v5.0 and v6.0, Hypertriglyceridemia, grade 1:
# "150 mg/dL - 300 mg/dL; 1.71 mmol/L - 3.42 mmol/L". The lower limit has no
# ">" sign, so 150 mg/dL (1.71 mmol/L) is grade 1. admiral: AVAL > 150.
trig_lower_limit_inclusive <- function(entry) {
  node <- when_node(entry$arms[[5]])
  stopifnot(identical(entry$arms[[5]]$then, "1"), identical(node$op, "gt"))
  node$op <- "ge"
  entry$arms[[5]]$when <- one_line(node)
  entry
}

# BDS-F10. CTCAE v5.0, GGT increased, grade 1: "2.0 - 2.5 x baseline if
# baseline was abnormal", the same words as Alkaline phosphatase increased,
# where admiral uses >=. admiral: AVAL > 2 * BASE for GGT.
ggt_two_times_baseline_inclusive <- function(entry) {
  node <- when_node(entry$arms[[9]])
  cmp <- node$args[[2]]
  stopifnot(
    identical(entry$arms[[9]]$then, "1"), identical(cmp$op, "gt"),
    isTRUE(all.equal(cmp$args[[2]]$args[[1]]$args[[1]], 2))
  )
  node$args[[2]]$op <- "ge"
  entry$arms[[9]]$when <- one_line(node)
  entry
}

# BDS-F03. CTCAE v5.0 and v6.0, the liver terms: "if baseline was abnormal" the
# grade is a multiple of the baseline. With BNRIND abnormal and no BASE the
# grade cannot be derived, so it is null. admiral gives "0". atoxgr
# (missing_base="uln") can grade these rows against ULN instead.
null_without_base <- function(entry) {
  stopifnot("BNRIND" %in% entry$required_vars, is.null(entry$arms[[1]]$then))
  no_base_arm <- list(
    when = one_line(list(op = "and", args = list(
      list(op = "in", args = list(list(var = "BNRIND"), list(param = "high_indicator"))),
      list(op = "is_na", args = list(list(var = "BASE")))
    ))),
    then = NULL
  )
  entry$arms <- append(entry$arms, list(no_base_arm), after = 1)
  entry
}

compose <- function(...) {
  fs <- list(...)
  function(entry) Reduce(function(e, f) f(e), fs, entry)
}

liver <- c(
  "Alanine aminotransferase increased", "Aspartate aminotransferase increased",
  "Alkaline phosphatase increased", "GGT increased", "Blood bilirubin increased"
)
v5_overrides <- c(
  setNames(rep(list(null_without_base), length(liver)), liver),
  list(
    "GGT increased" = compose(ggt_two_times_baseline_inclusive, null_without_base),
    "Hypertriglyceridemia" = trig_lower_limit_inclusive
  )
)
v5_overrides <- v5_overrides[!duplicated(names(v5_overrides), fromLast = TRUE)]
# CTCAE v6.0 Alkaline phosphatase increased has no BNRIND rule: admiral gives
# NA when BASE is missing, so it needs no override.
v6_liver <- setdiff(liver, "Alkaline phosphatase increased")
v6_overrides <- c(
  setNames(rep(list(null_without_base), length(v6_liver)), v6_liver),
  list("Hypertriglyceridemia" = trig_lower_limit_inclusive)
)
v4_overrides <- list("Hypertriglyceridemia" = trig_lower_limit_inclusive)

OVERRIDES <- list(
  ctcae_v4 = v4_overrides,
  ctcae_v4_uscv = v4_overrides,
  ctcae_v5 = v5_overrides,
  ctcae_v5_uscv = v5_overrides,
  ctcae_v6 = v6_overrides,
  ctcae_v6_uscv = v6_overrides
)

OPS <- c(
  "&" = "and", "|" = "or", ">" = "gt", "<" = "lt", ">=" = "ge", "<=" = "le",
  "==" = "eq", "!=" = "ne", "*" = "mul"
)

flatten <- function(e, f) {
  if (is.call(e) && identical(as.character(e[[1]]), "(")) e <- e[[2]]
  if (is.call(e) && identical(as.character(e[[1]]), f)) {
    return(c(flatten(e[[2]], f), flatten(e[[3]], f)))
  }
  list(e)
}

conv <- function(e) {
  if (is.numeric(e)) {
    stopifnot(length(e) == 1, !is.na(e))
    return(unname(e))
  }
  if (is.character(e)) return(list(str = e))
  if (is.logical(e)) {
    stopifnot(length(e) == 1, !is.na(e))
    return(e)
  }
  if (is.name(e)) {
    s <- as.character(e)
    if (s %in% c("TRUE", "FALSE")) return(s == "TRUE")
    if (grepl("_indicator$", s)) return(list(param = s))
    return(list(var = s))
  }
  stopifnot(is.call(e))
  f <- as.character(e[[1]])
  a <- as.list(e)[-1]
  if (f == "(") return(conv(a[[1]]))
  if (f %in% c("&", "|")) {
    return(list(op = OPS[[f]], args = lapply(flatten(e, f), conv)))
  }
  if (f %in% names(OPS)) return(list(op = OPS[[f]], args = lapply(a, conv)))
  if (f == "!") return(list(op = "not", args = list(conv(a[[1]]))))
  if (f == "is.na") return(list(op = "is_na", args = list(conv(a[[1]]))))
  if (f == "%in%") return(list(op = "in", args = lapply(a, conv)))
  if (f == "+") {
    if (length(a) == 1) return(conv(a[[1]]))
    return(list(op = "add", args = lapply(a, conv)))
  }
  if (f == "-") {
    if (length(a) == 1) {
      x <- conv(a[[1]])
      if (is.numeric(x)) return(-x)
      return(list(op = "neg", args = list(x)))
    }
    return(list(op = "sub", args = lapply(a, conv)))
  }
  if (f == "signif") {
    if (!identical(a[[2]], quote(signif_dig))) stop("signif() without signif_dig: ", deparse(e))
    return(list(op = "signif", args = list(conv(a[[1]]))))
  }
  if (f == "compute_duration") {
    if (!isTRUE(a$trunc_out) || !isFALSE(a$add_one)) stop("unsupported compute_duration: ", deparse(e))
    unit <- a$out_unit
    if (!unit %in% c("days", "months", "years")) stop("unsupported unit: ", unit)
    type <- if (is.null(a$type)) "duration" else a$type
    if (unit != "days" && type != "interval") stop("unsupported type: ", deparse(e))
    return(list(op = "age", unit = unit, args = list(conv(a$start_date), conv(a$end_date))))
  }
  stop("unsupported call ", f, ": ", deparse(e))
}

conv_case_when <- function(code) {
  e <- parse(text = code)[[1]]
  # A subgroup that DAIDS does not grade holds the code NA_character_: no arm, null grade.
  if (identical(e, quote(NA_character_))) return(list())
  stopifnot(identical(as.character(e[[1]]), "case_when"))
  lapply(as.list(e)[-1], function(arm) {
    stopifnot(identical(as.character(arm[[1]]), "~"))
    value <- arm[[3]]
    then <- if (identical(value, quote(NA_character_))) NULL else value
    if (!is.null(then) && !(is.character(then) && then %in% c("0", "1", "2", "3", "4"))) {
      stop("unsupported case_when value: ", deparse(value))
    }
    list(when = one_line(conv(arm[[2]])), then = then)
  })
}

one_line <- function(node) {
  structure(toJSON(node, auto_unbox = TRUE, digits = NA), class = "json")
}

text_or_null <- function(row, col) {
  if (!col %in% names(row)) return(NULL)
  v <- row[[col]]
  if (is.na(v)) NULL else v
}

for (system in names(FILES)) {
  dataset <- FILES[[system]]
  meta <- getExportedValue("admiral", dataset)
  criteria <- lapply(seq_len(nrow(meta)), function(i) {
    row <- meta[i, ]
    filter_code <- text_or_null(row, "FILTER")
    entry <- list(
      term = row$TERM,
      direction = row$DIRECTION,
      unit = text_or_null(row, "UNIT_CHECK"),
      required_vars = I(trimws(strsplit(row$VAR_CHECK, ",")[[1]])),
      subgroup = text_or_null(row, "SUBGROUP"),
      filter = if (is.null(filter_code)) NULL else one_line(conv(parse(text = filter_code)[[1]])),
      arms = conv_case_when(row$GRADE_CRITERIA_CODE),
      source = list(
        soc = text_or_null(row, "SOC"),
        grade_1 = text_or_null(row, "GRADE_1"),
        grade_2 = text_or_null(row, "GRADE_2"),
        grade_3 = text_or_null(row, "GRADE_3"),
        grade_4 = text_or_null(row, "GRADE_4"),
        grade_5 = text_or_null(row, "GRADE_5"),
        comment = text_or_null(row, "COMMENT"),
        grade_criteria_code = row$GRADE_CRITERIA_CODE,
        filter = filter_code
      )
    )
    override <- OVERRIDES[[system]][[row$TERM]]
    if (!is.null(override)) entry <- override(entry)
    entry
  })
  out <- list(
    schema_version = SCHEMA_VERSION,
    version = sub("_uscv$", "", system),
    unit_system = if (grepl("_uscv$", system)) "USCV" else "SI",
    source = list(
      package = "admiral",
      package_version = as.character(packageVersion("admiral")),
      dataset = dataset,
      generated_by = "scripts/regen_grading_criteria.R"
    ),
    criteria = criteria
  )
  path <- file.path(OUT_DIR, paste0(system, ".json"))
  json <- toJSON(
    out,
    auto_unbox = TRUE, null = "null", digits = NA, pretty = 2, json_verbatim = TRUE
  )
  writeLines(json, path, useBytes = TRUE)
  cat(sprintf("%-14s %3d terms -> %s\n", system, length(criteria), path))
}

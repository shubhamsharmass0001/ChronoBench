export type CronErrorCode =
  | "EMPTY_EXPRESSION"
  | "INVALID_FIELD_COUNT"
  | "INVALID_SECOND"
  | "INVALID_MINUTE"
  | "INVALID_HOUR"
  | "INVALID_DAY"
  | "INVALID_MONTH"
  | "INVALID_WEEKDAY"
  | "IMPOSSIBLE_DATE"
  | "INVALID_TIMEZONE"
  | "INVALID_TIMESTAMP"
  | "INVALID_ALIAS"
  | "SEARCH_EXHAUSTED"
  | "INVALID_OPERATION"
  | "INTERNAL_ERROR";

export class CronError extends Error {
  readonly code: CronErrorCode;
  readonly expression?: string;

  constructor(code: CronErrorCode, message: string, expression?: string) {
    super(message);
    this.name = "CronError";
    this.code = code;
    this.expression = expression;
  }
}

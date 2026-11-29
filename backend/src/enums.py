from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    READER = "reader"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Verdict(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class RetestVerdict(StrEnum):
    SAME = "same"
    DIFFERENT = "different"


class RetestStatus(StrEnum):
    ACTIVE = "active"
    WITHDRAWN = "withdrawn"

"""HTTP endpoint for a run's kilometres (``/api/v1/run_splits``). Only the owner reads them."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Security, status
from sqlalchemy.orm import Session

import activities.activity.models as activities_models
import auth.dependencies as auth_dependencies
import core.database as core_database
import run_splits.schema as run_splits_schema
import run_splits.service as run_splits_service

router = APIRouter()


@router.get("/activities/{activity_id}", response_model=run_splits_schema.RunSplitsOut)
def get_run_splits(
    activity_id: int,
    _validate_access_token: Annotated[Callable, Depends(auth_dependencies.validate_access_token)],
    _check_scopes: Annotated[Callable, Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
    token_user_id: Annotated[int, Depends(auth_dependencies.get_sub_from_access_token)],
    db: Annotated[Session, Depends(core_database.get_db)],
) -> run_splits_schema.RunSplitsOut:
    """Pace, heart rate and climb per kilometre of one of the user's runs."""
    activity = db.get(activities_models.Activity, activity_id)
    if activity is None or activity.user_id != token_user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found")
    result = run_splits_service.splits_of(activity, db)
    partial = run_splits_service.partial_track(activity)
    return run_splits_schema.RunSplitsOut(
        splits=[
            run_splits_schema.SplitOut(
                number=split.number,
                distance_m=split.distance_m,
                moving_s=split.moving_s,
                pace_s_per_km=split.pace_s,
                average_hr=split.average_hr,
                net_elevation_m=split.net_elevation_m,
                gps_gap=split.gps_gap,
            )
            for split in (result.splits if result else [])
        ],
        fastest=result.fastest.number if result and result.fastest else None,
        slowest=result.slowest.number if result and result.slowest else None,
        missing_start_s=partial.missing_start_s if partial else None,
        missing_end_s=partial.missing_end_s if partial else None,
    )

"""Evaluation datasets and runs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import ContainerDep
from app.schemas.evaluation import (
    EvalDatasetIn,
    EvalDatasetList,
    EvalDatasetOut,
    EvalRunIn,
    EvalRunList,
    EvalRunOut,
)

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("/datasets", response_model=EvalDatasetOut, status_code=201)
def create_dataset(container: ContainerDep, body: EvalDatasetIn) -> EvalDatasetOut:
    return container.datasets.create(body)


@router.get("/datasets", response_model=EvalDatasetList)
def list_datasets(container: ContainerDep) -> EvalDatasetList:
    return EvalDatasetList(items=container.datasets.list_all())


@router.get("/datasets/{dataset_id}", response_model=EvalDatasetOut)
def get_dataset(container: ContainerDep, dataset_id: str) -> EvalDatasetOut:
    return container.datasets.get(dataset_id)


@router.put("/datasets/{dataset_id}", response_model=EvalDatasetOut)
def update_dataset(container: ContainerDep, dataset_id: str, body: EvalDatasetIn) -> EvalDatasetOut:
    return container.datasets.update(dataset_id, body)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(container: ContainerDep, dataset_id: str) -> Response:
    container.datasets.delete(dataset_id)
    return Response(status_code=204)


@router.post("/runs", response_model=EvalRunOut)
def create_run(container: ContainerDep, body: EvalRunIn) -> EvalRunOut:
    return container.evaluation.run(body.dataset_id, body.k, body.methods)


@router.get("/runs", response_model=EvalRunList)
def list_runs(
    container: ContainerDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> EvalRunList:
    return EvalRunList(items=container.evaluation.list_runs(limit))


@router.get("/runs/{run_id}", response_model=EvalRunOut)
def get_run(container: ContainerDep, run_id: str) -> EvalRunOut:
    return container.evaluation.get_run(run_id)

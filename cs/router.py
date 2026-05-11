from fastapi import APIRouter

from cs.graph.router import router as graph_router
from cs.jobs.router import router as jobs_router
from cs.projects.router import router as projects_router

router = APIRouter(prefix="/cs", tags=["cs"])
router.include_router(projects_router)
router.include_router(jobs_router)
router.include_router(graph_router)

from fastapi import APIRouter

from cs.graph.router import router as graph_router
from cs.issues.router import router as issues_router
from cs.jobs.router import router as jobs_router
from cs.projects.router import router as projects_router
from cs.tutorial.router import router as tutorial_router

router = APIRouter(prefix="/cs", tags=["cs"])
router.include_router(projects_router)
router.include_router(jobs_router)
router.include_router(graph_router)
router.include_router(tutorial_router)
router.include_router(issues_router)

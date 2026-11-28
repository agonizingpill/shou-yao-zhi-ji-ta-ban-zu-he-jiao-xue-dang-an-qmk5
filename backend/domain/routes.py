from domain.lesson_demos_api import router as lesson_demos
from domain.axes_api import router as axes
from domain.beats_api import router as beats
from domain.looms_api import router as looms
from domain.practice_api import router as practice
from domain.segments_api import router as segments

routers = (looms, segments, axes, lesson_demos, beats, practice,)

# Where the code is

The package has two ways to track. The **pipelines** are the current way. The older **`Tracker`** is in `legacy/`.

| Folder | What it has |
| --- | --- |
| `pipelines/` | Load, check, save and run a pipeline file. |
| `pipelines/nodes/` | The node types, in one folder for each family. |
| `detectors/object_detectors/` | Finds boxes. One detector runs each ONNX object model from its sidecar. |
| `detectors/keypoint_detectors/` | Finds named points. One detector runs each ONNX keypoint model from its sidecar. `mediapipe/` runs MediaPipe. |
| `detectors/marker_detectors/` | ChArUco boards and ArUco markers, found with OpenCV. They are mainly for calibration, and they run beside a pipeline, not in it. |
| `detectors/models/` | Finds, downloads and opens model files. It also keeps the list of online repositories. |
| `detectors/processing/` | `pre/` prepares the image and `post/` reads the result of the model. |
| `model_spec/` | Reads and checks a sidecar, the file that describes a model. |
| `model_zoo/` | The sidecars and the pipelines of this package. |
| `eps/` | Installs and chooses Execution Providers. |
| `library/` | Lists each download with its size and licenses, and removes it. |
| `io/`, `config/`, `data_primitives/`, `sessions/`, `annotation/` | Used by the current code and by `legacy/`. |
| `legacy/` | The older `Tracker` and all the code that only it uses. |

## The nodes

| Family | Node | What it does |
| --- | --- | --- |
| Detectors | `onnx_model` | Runs an ONNX model. The model decides if the node gives boxes or keypoints. |
| | `mediapipe_tasks` | Runs a MediaPipe task and gives keypoints. |
| Boxes | `boxes_from_points` | Makes a box around keypoints. |
| | `hold_boxes` | Keeps the previous box while the new box is almost the same. |
| | `smooth_boxes` | Makes the movement of a box steady. |
| Keypoints | `assign_keypoints` | Gives hands or a face to the correct person. |
| | `associate` | Gives each person or hand a track ID that stays. |
| | `merge` | Joins body, hands and face into one set. |
| | `smooth_keypoint_scores` | Makes the score of each keypoint change slowly. |
| | `smooth_keypoints` | Makes the movement of keypoints steady. |
| Flow | `redetect_trigger` | Says when the detector must run again. |
| | `flag_when` | Makes a yes or a no from a value. |
| | `gate` | Lets a value through, or stops it. |
| | `first_of` | Takes the first input that is not empty. |

To add a node, add its class to `pipelines/nodes/types.py`, its settings to `params.py`, its code to the folder of its family,
and its line to `NODE_KINDS` in `registry.py`. An editor reads its name and its family from `types.py`.

## Before `legacy/` can go

- DeepLabCut models run only through the older `Tracker`. They need a place in the pipelines.
- FreeMoCap finds its calibration board through a `Tracker`.
- `tests/test_layout.py` lists the few current files that name `legacy/`.

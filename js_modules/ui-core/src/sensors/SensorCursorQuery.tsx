import {gql} from '../apollo-client';
import {PYTHON_ERROR_FRAGMENT} from '../app/PythonErrorFragment';

export const SENSOR_CURSOR_QUERY = gql`
  query SensorCursorQuery($id: String!, $selector: InstigationSelector!) {
    instigationStateOrError(id: $id, instigationSelector: $selector) {
      ... on InstigationState {
        id
        typeSpecificData {
          ... on SensorData {
            lastCursor
          }
        }
      }
      ...PythonErrorFragment
    }
  }
  ${PYTHON_ERROR_FRAGMENT}
`;

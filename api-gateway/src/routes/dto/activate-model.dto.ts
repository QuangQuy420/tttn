import { IsString, Matches } from 'class-validator';
import { MODEL_VERSION_PATTERN } from '../../common/pattern.pipe';

/**
 * Body for `PUT /api/admin/ai/{face-shape,preference}-models/active`. The
 * upstream service checks that the version exists and loads (the source of
 * truth); this only rejects a malformed name at the gateway edge.
 */
export class ActivateModelDto {
  @IsString({ message: 'version phải là chuỗi' })
  @Matches(MODEL_VERSION_PATTERN, {
    message: 'version không đúng định dạng phiên bản mô hình',
  })
  version: string;
}

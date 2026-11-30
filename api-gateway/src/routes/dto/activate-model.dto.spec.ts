import { ArgumentMetadata, BadRequestException, ValidationPipe } from '@nestjs/common';
import { ActivateModelDto } from './activate-model.dto';

/** Same pipe options as the PUT body pipe in `admin-analytics.controller.ts`. */
describe('ActivateModelDto', () => {
  const pipe = new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true });
  const meta: ArgumentMetadata = { type: 'body', metatype: ActivateModelDto, data: '' };

  it('accepts a valid model version (AC12)', async () => {
    await expect(
      pipe.transform({ version: 'v2-full-real-20261005-svm' }, meta),
    ).resolves.toEqual({ version: 'v2-full-real-20261005-svm' });
  });

  it('rejects a malformed version such as `..` with 400 (AC22)', async () => {
    await expect(pipe.transform({ version: '..' }, meta)).rejects.toBeInstanceOf(
      BadRequestException,
    );
  });
});

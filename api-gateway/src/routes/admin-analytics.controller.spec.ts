import { BadRequestException } from '@nestjs/common';
import { GUARDS_METADATA, ROUTE_ARGS_METADATA } from '@nestjs/common/constants';
import { JwtGuard } from '../auth/jwt.guard';
import { PERMISSIONS_KEY } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { ModelReportFilePipe, ModelVersionPipe } from '../common/pattern.pipe';
import { AdminAnalyticsProxyService } from '../services/admin-analytics-proxy.service';
import {
  AdminAiController,
  AdminAnalyticsController,
} from './admin-analytics.controller';

describe('Admin analytics controllers', () => {
  const handlers: Array<[string, (...args: never[]) => unknown]> = [
    ['AdminAiController.getFaceShapeModel', AdminAiController.prototype.getFaceShapeModel],
    ['AdminAiController.getPreferenceModel', AdminAiController.prototype.getPreferenceModel],
    ['AdminAiController.listFaceShapeModels', AdminAiController.prototype.listFaceShapeModels],
    ['AdminAiController.getFaceShapeModelVersion', AdminAiController.prototype.getFaceShapeModelVersion],
    ['AdminAiController.getFaceShapeModelFile', AdminAiController.prototype.getFaceShapeModelFile],
    ['AdminAiController.activateFaceShapeModel', AdminAiController.prototype.activateFaceShapeModel],
    ['AdminAiController.listPreferenceModels', AdminAiController.prototype.listPreferenceModels],
    ['AdminAiController.getPreferenceModelVersion', AdminAiController.prototype.getPreferenceModelVersion],
    ['AdminAiController.getPreferenceModelFile', AdminAiController.prototype.getPreferenceModelFile],
    ['AdminAiController.activatePreferenceModel', AdminAiController.prototype.activatePreferenceModel],
    ['AdminAnalyticsController.getDailyEvents', AdminAnalyticsController.prototype.getDailyEvents],
    ['AdminAnalyticsController.getFunnel', AdminAnalyticsController.prototype.getFunnel],
    ['AdminAnalyticsController.getTopProducts', AdminAnalyticsController.prototype.getTopProducts],
    ['AdminAnalyticsController.getFaceShapes', AdminAnalyticsController.prototype.getFaceShapes],
  ];

  it.each(handlers)(
    '%s is protected by JwtGuard + PermissionsGuard with order:manage (AC8, AC21)',
    (_name, handler) => {
      expect(Reflect.getMetadata(GUARDS_METADATA, handler)).toEqual([
        JwtGuard,
        PermissionsGuard,
      ]);
      expect(Reflect.getMetadata(PERMISSIONS_KEY, handler)).toEqual(['order:manage']);
    },
  );

  it.each(['getFaceShapeModelFile', 'getPreferenceModelFile'] as const)(
    'AdminAiController.%s validates :version and :name, rejecting `..` with 400 (AC22)',
    (method) => {
      const args = Reflect.getMetadata(ROUTE_ARGS_METADATA, AdminAiController, method) as Record<
        string,
        { data: string; pipes: unknown[] }
      >;
      const pipesOf = (name: string) =>
        Object.values(args).find((arg) => arg.data === name)?.pipes;
      expect(pipesOf('version')).toEqual([ModelVersionPipe]);
      expect(pipesOf('name')).toEqual([ModelReportFilePipe]);

      for (const pipe of [ModelVersionPipe, ModelReportFilePipe]) {
        expect(() => pipe.transform('..')).toThrow(BadRequestException);
        expect(() => pipe.transform('../secret.png')).toThrow('Tham số đường dẫn không hợp lệ');
      }
      expect(ModelVersionPipe.transform('v2-full-real-20261005-svm')).toBe(
        'v2-full-real-20261005-svm',
      );
      expect(ModelReportFilePipe.transform('confusion_svm.png')).toBe('confusion_svm.png');
    },
  );

  describe('AdminAnalyticsController', () => {
    let controller: AdminAnalyticsController;
    let proxy: { getTopProducts: jest.Mock };

    const data = { success: true, data: { items: [] } };

    beforeEach(() => {
      proxy = { getTopProducts: jest.fn().mockResolvedValue(data) };
      controller = new AdminAnalyticsController(
        proxy as unknown as AdminAnalyticsProxyService,
      );
    });

    it('forwards only the query values the caller sent, so upstream applies defaults', async () => {
      const result = await controller.getTopProducts({
        source: 'all',
        eventType: 'VIEW',
        limit: 10,
        from: undefined,
        to: undefined,
      });

      expect(proxy.getTopProducts).toHaveBeenCalledWith({
        source: 'all',
        eventType: 'VIEW',
        limit: 10,
      });
      expect(result).toEqual(data);
    });
  });
});

module.exports = {
  testEnvironment: 'jsdom',
  setupFilesAfterEnv: ['<rootDir>/frontend/src/setup-jest.ts'],
  testPathIgnorePatterns: ['/node_modules/', '/.git/'],
  moduleResolution: 'node',
  transform: {
    '^.+\.tsx?$': 'ts-jest',
  },
};
